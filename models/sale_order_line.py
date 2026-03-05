# -*- coding: utf-8 -*-

from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    lead_line_id = fields.Many2one('crm.lead.line', string='Opportunity Line', index=True, ondelete='set null',
                                   copy=False)
