# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    lead_line = fields.One2many('crm.lead.line', 'lead_id', string='Lead Line', copy=False)
    note = fields.Html(string="Terms and conditions", copy=False)
    tax_totals = fields.Binary(compute='_compute_tax_totals', exportable=False, copy=False)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', copy=False)
    currency_rate = fields.Float(string="Currency Rate", compute='_compute_currency_rate',
                                 store=True, precompute=True, copy=False)
    amount_untaxed = fields.Monetary(string="Untaxed Amount", store=True, compute='_compute_amounts', tracking=5,
                                     copy=False)
    amount_tax = fields.Monetary(string="Taxes", store=True, compute='_compute_amounts', copy=False)
    amount_total = fields.Monetary(string="Total", store=True, compute='_compute_amounts', tracking=4, copy=False)
    sequence = fields.Integer(default=10, copy=False)
    sale_order = fields.Many2one('sale.order', string='Sale Order', copy=False)
    fiscal_position_id = fields.Many2one(
        comodel_name='account.fiscal.position',
        string="Fiscal Position",
        compute='_compute_fiscal_position_id',
        store=True, readonly=False, precompute=True, check_company=True,
        help="Fiscal positions are used to adapt taxes and accounts for particular customers or sales orders/invoices."
            "The default value comes from the customer.",
    )

    @api.depends('currency_id', 'company_id')
    def _compute_currency_rate(self):
        for lead in self:
            lead.currency_rate = self.env['res.currency']._get_conversion_rate(
                from_currency=lead.company_id.currency_id,
                to_currency=lead.currency_id,
                company=lead.company_id,
                date=fields.Datetime.now().date(),
            )

    @api.depends('lead_line.price_subtotal', 'lead_line.price_tax', 'lead_line.price_total')
    def _compute_amounts(self):
        """Compute the total amounts of the SO."""
        for lead in self:
            lead_lines = lead.lead_line.filtered(lambda x: not x.display_type)
            if lead.company_id.tax_calculation_rounding_method == 'round_globally':
                tax_results = self.env['account.tax']._compute_taxes([
                    line._convert_to_tax_base_line_dict()
                    for line in lead_lines
                ])
                totals = tax_results['totals']
                amount_untaxed = totals.get(lead.currency_id, {}).get('amount_untaxed', 0.0)
                amount_tax = totals.get(lead.currency_id, {}).get('amount_tax', 0.0)
            else:
                amount_untaxed = sum(lead_lines.mapped('price_subtotal'))
                amount_tax = sum(lead_lines.mapped('price_tax'))

            lead.amount_untaxed = amount_untaxed
            lead.amount_tax = amount_tax
            lead.amount_total = lead.amount_untaxed + lead.amount_tax

    @api.depends_context('lang')
    @api.depends('lead_line.price_subtotal', 'currency_id', 'company_id')
    def _compute_tax_totals(self):
        accounttax = self.env['account.tax']
        for lead in self:
            lead_lines = lead.lead_line.filtered(lambda x: not x.display_type)
            base_lines = [line._prepare_base_line_for_taxes_computation() for line in lead_lines]
            accounttax._add_tax_details_in_base_lines(base_lines, lead.company_id)
            accounttax._round_base_lines_tax_details(base_lines, lead.company_id)
            lead.tax_totals = accounttax._get_tax_totals_summary(
                base_lines=base_lines,
                currency=lead.currency_id or lead.company_id.currency_id,
                company=lead.company_id,
            )

    def action_sale_quotations_new(self):
        self.ensure_one()
        if not self.partner_id:
            raise ValidationError(_("Please add a contact to the lead before creating a quotation."))
        else:
            # Create Sale Order
            sale_order = self.env['sale.order'].create({
                'partner_id': self.partner_id.id,
                'opportunity_id': self.id,
                'company_id': self.company_id.id or self.env.company.id,
                'origin': self.name,
                'note': self.note,
            })
            self.sale_order = sale_order.id
            # Transfer crm.lead.line To sale.order.line
            for line in self.lead_line:
                sale_order_line_vals = {
                    'order_id': sale_order.id,
                    'name': line.name,
                    'sequence': line.sequence,
                }
                if line.display_type in ('line_section', 'line_note'):
                    sale_order_line_vals['display_type'] = line.display_type
                else:
                    sale_order_line_vals.update({
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.product_uom_qty,
                        'product_uom': line.product_uom.id,
                        'price_unit': line.price_unit,
                        'tax_id': [(6, 0, line.tax_id.ids)],
                        'analytic_distribution': line.analytic_distribution,
                        'lead_line_id': line.id,
                    })

                so_line = self.env['sale.order.line'].create(sale_order_line_vals)
                line.sale_order_line_id = so_line.id
            # Open Sale Order
            return {
                'type': 'ir.actions.act_window',
                'name': 'Quotations',
                'view_mode': 'form',
                'target': 'current',
                'res_model': 'sale.order',
                'res_id': sale_order.id
            }
            # action = self.env["ir.actions.actions"]._for_xml_id("sale.action_quotations_with_onboarding")
            # action['views'] = [(self.env.ref('sale.view_order_form').id, 'form')]
            # action['res_id'] = sale_order.id
            # return action


    @api.depends('partner_id', 'company_id')
    def _compute_fiscal_position_id(self):
        """
        Trigger the change of fiscal position when the shipping address is modified.
        """
        cache = {}
        for order in self:
            if not order.partner_id:
                order.fiscal_position_id = False
                continue
            fpos_id_before = order.fiscal_position_id.id
            key = (order.company_id.id, order.partner_id.id)
            if key not in cache:
                cache[key] = self.env['account.fiscal.position'].with_company(
                    order.company_id
                )._get_fiscal_position(order.partner_id).id
            if fpos_id_before != cache[key] and order.lead_line:
                order.show_update_fpos = True
            order.fiscal_position_id = cache[key]

    def action_show_variants(self):
        self.ensure_one()
        return {
            'name': 'Add Product Line',
            'type': 'ir.actions.act_window',
            'res_model': 'crm.product.configurator.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'crm.lead',
                'active_id': self.id,
            }
        }
