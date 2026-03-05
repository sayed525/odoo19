# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    lead_id = fields.Many2one('crm.lead', string='Lead Line', copy=False)
    lead_line_count = fields.Integer(string='Opportunity Lines', compute='_compute_lead_line_count')

    def _prepare_sale_order_lines_lead(self, record):
        data = {
            'product_id': record.product_id.id,
            'name': record.description,
            'product_uom_qty': record.qty,
            'product_uom': record.product_uom.id,
            'price_unit': record.product_id.lst_price
        }
        return data

    @api.onchange('lead_id')
    def lead_id_change(self):
        if not self.lead_id:
            return {}
        if not self.partner_id:
            self.partner_id = self.lead_id.partner_id.id
        new_lines = self.env['sale.order.line']
        for line in self.lead_id.lead_line:
            data = self._prepare_sale_order_lines_lead(line)
            new_line = new_lines.new(data)
            new_lines += new_line
        self.order_line += new_lines
        return {}

    def _compute_lead_line_count(self):
        for order in self:
            order.lead_line_count = self.env['sale.order.line'].search_count([
                ('order_id', '=', order.id),
                ('lead_line_id', '!=', False)
            ])

    def action_view_lead_lines(self):
        self.ensure_one()
        lead_line_ids = self.env['sale.order.line'].search([
            ('order_id', '=', self.id),
            ('lead_line_id', '!=', False)
        ]).mapped('lead_line_id').ids
        return {
            'type': 'ir.actions.act_window',
            'name': 'Opportunity Lines',
            'res_model': 'crm.lead.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', lead_line_ids)],
        }
