# -*- coding: utf-8 -*-
from collections import defaultdict
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CrmLeadLine(models.Model):
    _name = 'crm.lead.line'
    _inherit = 'analytic.mixin'
    _description = "Crm Lead Line"
    _rec_names_search = ['name', 'lead_id.name']
    _order = 'lead_id, sequence, id'
    _check_company_auto = True

    lead_id = fields.Many2one('crm.lead', string="Lead Reference", required=True, ondelete='cascade',
                              index=True)
    sequence = fields.Integer(string="Sequence", default=10)
    company_id = fields.Many2one(related='lead_id.company_id', store=True, index=True, precompute=True)
    currency_id = fields.Many2one(related='lead_id.company_currency', depends=['lead_id.company_currency'], store=True,
                                  precompute=True)
    lead_partner_id = fields.Many2one(related='lead_id.partner_id', string="Customer", store=True, index=True,
                                      precompute=True)
    display_type = fields.Selection(selection=[('line_section', "Section"), ('line_note', "Note")], default=False,
                                    copy=False)
    product_id = fields.Many2one(comodel_name='product.product', string="Product", change_default=True,
                                 ondelete='restrict', check_company=True, index='btree_not_null',
                                 domain="[('sale_ok', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    product_template_id = fields.Many2one(string="Product Template", comodel_name='product.template',
                                          compute='_compute_product_template_id', readonly=False,
                                          search='_search_product_template_id', domain=[('sale_ok', '=', True)])
    name = fields.Text(string="Description", compute='_compute_name', store=True, readonly=False, required=True,
                       copy=False, precompute=True)
    product_uom_qty = fields.Float(string="Quantity", digits='Product Unit of Measure', default=1.0, store=True,
                                   readonly=False, required=True)
    digits_product_uom_category_id = fields.Many2one(related='product_id.uom_id.category_id', depends=['product_id'])
    product_uom = fields.Many2one(comodel_name='uom.uom', string="Unit of Measure", compute='_compute_product_uom',
                                  store=True, readonly=False, precompute=True, ondelete='restrict',
                                  domain="[('id', 'in', allowed_uom_ids)]")
    price_unit = fields.Float(string="Unit Price", digits='Product Price', readonly=False, required=True)
    tax_id = fields.Many2many('account.tax', string="Taxes", compute='_compute_tax_id', store=True, readonly=False,
                              precompute=True, context={'active_test': False}, check_company=True)
    price_subtotal = fields.Monetary(string="Subtotal", compute='_compute_amount', store=True, precompute=True,
                                     copy=False)
    price_tax = fields.Float(string="Total Tax", compute='_compute_amount', store=True, precompute=True)
    price_total = fields.Monetary(string="Total", compute='_compute_amount', store=True, precompute=True)
    analytic_line_ids = fields.One2many('account.analytic.line', 'lead_line',
                                        string="Analytic Lines")
    analytic_distribution = fields.Json('Analytic Distribution', compute="_compute_analytic_distribution",
                                        store=True, copy=True, readonly=False)
    sale_order_line_id = fields.Many2one('sale.order.line', string='Sale Order Line')

    def _get_custom_compute_tax_cache_key(self):
        """Hook method to be able to set/get cached taxes while computing them"""
        return tuple()


    @api.depends('product_id', 'company_id')
    def _compute_tax_id(self):
        lines_by_company = defaultdict(lambda: self.env['crm.lead.line'])
        cached_taxes = {}
        for line in self:
            if line.product_id.type == 'combo':
                line.tax_id = False
                continue
            lines_by_company[line.company_id] += line
        for company, lines in lines_by_company.items():
            for line in lines.with_company(company):
                taxes = None
                if line.product_id:
                    taxes = line.product_id.taxes_id._filter_taxes_by_company(company)
                if not line.product_id or not taxes:
                    # Nothing to map
                    line.tax_id = False
                    continue
                fiscal_position = line.lead_id.fiscal_position_id
                cache_key = (fiscal_position.id, company.id, tuple(taxes.ids))
                cache_key += line._get_custom_compute_tax_cache_key()
                if cache_key in cached_taxes:
                    result = cached_taxes[cache_key]
                else:
                    result = fiscal_position.map_tax(taxes)
                    cached_taxes[cache_key] = result
                # If company_id is set, always filter taxes by the company
                line.tax_id = result

    def _prepare_base_line_for_taxes_computation(self, **kwargs):
        self.ensure_one()
        return self.env['account.tax']._prepare_base_line_for_taxes_computation(
            self,
            **{
                'tax_ids': self.tax_id,
                'quantity': self.product_uom_qty,
                'partner_id': self.lead_id.partner_id,
                'currency_id': self.lead_id.currency_id or self.lead_id.company_id.currency_id,
                'rate': self.lead_id.currency_rate,
                **kwargs,
            },
        )

    @api.depends('product_uom_qty', 'price_unit', 'tax_id')
    def _compute_amount(self):
        for lead in self:
            base_line = lead._prepare_base_line_for_taxes_computation()
            self.env['account.tax']._add_tax_details_in_base_line(base_line, lead.company_id)
            lead.price_subtotal = base_line['tax_details']['raw_total_excluded_currency']
            lead.price_total = base_line['tax_details']['raw_total_included_currency']
            lead.price_tax = lead.price_total - lead.price_subtotal


    @api.depends('product_id')
    def _compute_name(self):
        for line in self:
            lang = line._get_lang()
            if lang != self.env.lang:
                line = line.with_context(lang=lang)

            if line.product_id.description_sale:
                line.name = line.product_id.description_sale
            else:
                line.name = line.product_id.name
                continue


    @api.depends('product_id')
    def _compute_product_template_id(self):
        for line in self:
            line.product_template_id = line.product_id.product_tmpl_id

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            line.price_unit = line.product_id.lst_price
            _logger.debug("Product ID onchange: setting price_unit for product %s", line.product_id.id)

    @api.depends('product_id')
    def _compute_product_uom(self):
        for line in self:
            if not line.product_uom or (line.product_id.uom_id.id != line.product_uom.id):
                line.product_uom = line.product_id.uom_id

    def _search_product_template_id(self, operator, value):
        return [('product_id.product_tmpl_id', operator, value)]

    def _get_lang(self):
        self.ensure_one()

        if self.lead_id.partner_id.lang and not self.lead_id.partner_id.is_public:
            return self.lead_id.partner_id.lang
        return self.env.lang


    def action_configure_product(self):
        self.ensure_one()
        if not self.product_id:
            raise UserError("Please select a product first")

        return {
            'name': 'Configure Product',
            'type': 'ir.actions.act_window',
            'res_model': 'crm.product.configurator.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'crm.lead.line',
                'active_id': self.id,
                'default_product_template_id': self.product_id.product_tmpl_id.id,
            }
        }
