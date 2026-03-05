from odoo import fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    lead_line = fields.Many2one('crm.lead.line', string='Crm Lead Item', index=True, ondelete="cascade", copy=False)
