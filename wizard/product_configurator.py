from odoo import api, fields, models
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class ProductConfiguratorWizard(models.TransientModel):
    _name = 'crm.product.configurator.wizard'
    _description = 'Product Configurator Wizard'

    lead_id = fields.Many2one('crm.lead', string='Lead')
    lead_line = fields.Many2one('crm.lead.line', string='Lead Line')
    product_template_id = fields.Many2one('product.template', string='Product Template', required=True)
    line_ids = fields.One2many('crm.product.configurator.wizard.line', 'wizard_id', string='Attribute Lines')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        _logger.debug("ProductConfiguratorWizard default_get called")
        if self.env.context.get('active_model') == 'crm.lead' and self.env.context.get('active_id'):
            lead = self.env['crm.lead'].browse(self.env.context.get('active_id'))
            res.update({
                'lead_id': lead.id,
            })
        elif self.env.context.get('active_model') == 'crm.lead.line' and self.env.context.get('active_id'):
            lead_line = self.env['crm.lead.line'].browse(self.env.context.get('active_id'))
            # Get product variant attribute values
            product = lead_line.product_id
            if not product:
                raise UserError("Please select a product first")
            res.update({
                'lead_line': lead_line.id,
                'lead_id': lead_line.lead_id.id,
                'product_category_id': lead_line.product_id.categ_id.id,
                'product_template_id': lead_line.product_id.product_tmpl_id.id,
            })
        return res

    @api.onchange('product_template_id')
    def _onchange_product_template_id(self):
        self.ensure_one()
        self.line_ids.unlink()
        if self.product_template_id:
            self._update_line_ids(self.product_template_id, self.lead_line)

    def _update_line_ids(self, product, lead_line):
        if product:
            if lead_line.product_template_id != product:
                self.line_ids = [(0, 0, {
                    'attribute_id': attr_line.attribute_id.id,
                }) for attr_line in product.attribute_line_ids]
                for line in self.line_ids:
                    count = self.env['product.attribute.value'].search([('attribute_id', '=', line.attribute_id.id),
                                                                        ('pav_attribute_line_ids.product_tmpl_id', '=',
                                                                         product.id)])
                    _logger.debug("Found %d attribute values for attribute %s", len(count), line.attribute_id.name)
                    if len(count) == 1:
                        line.attribute_value_id = count.id
            else:
                self.line_ids.unlink()
                self.line_ids = [(0, 0, {
                    'attribute_id': ptav.attribute_id.id,
                    'attribute_value_id': ptav.product_attribute_value_id.id,
                }) for ptav in lead_line.product_id.product_template_attribute_value_ids]

    def action_confirm(self):
        """Find and set the product variant based on selected attributes"""
        self.ensure_one()
        ptav_domain = [('product_tmpl_id', '=', self.product_template_id.id)]
        for line in self.line_ids:
            ptav_domain.append(
                ('product_template_attribute_value_ids.product_attribute_value_id', '=', line.attribute_value_id.id))
        # Find matching product template attribute values
        product = self.env['product.product'].search(ptav_domain, limit=1)
        if not product:
            raise UserError("No product found with the selected attribute values")

        if self.lead_line:
            # Update existing Lead line
            self.lead_line.product_id = product.id
        else:
            # Create new Lead line
            self.env['crm.lead.line'].create({
                'lead_id': self.lead_id.id,
                'product_id': product.id,
                'product_uom_qty': 1.0,
                'price_unit': product.lst_price or product.standard_price or 0.0,
            })

        return {'type': 'ir.actions.act_window_close'}

    def action_add_line(self):
        """Add a new attribute line"""
        self.ensure_one()
        if not self.product_template_id:
            raise UserError("Please select a product first")

        # Get attributes that are not already in lines
        existing_attrs = self.line_ids.mapped('attribute_id')
        available_attrs = self.product_template_id.attribute_line_ids.mapped('attribute_id') - existing_attrs

        if not available_attrs:
            raise UserError("All attributes have been added")

        # Add the first available attribute
        self.write({
            'line_ids': [(0, 0, {
                'attribute_id': available_attrs[0].id,
            })]
        })
        return True


class ProductConfiguratorWizardLine(models.TransientModel):
    _name = 'crm.product.configurator.wizard.line'
    _description = 'Product Configurator Wizard Line'

    wizard_id = fields.Many2one('crm.product.configurator.wizard', string='Wizard')
    product_template_id = fields.Many2one(related='wizard_id.product_template_id')
    attribute_id = fields.Many2one('product.attribute', string='Attribute')
    attribute_value_id = fields.Many2one('product.attribute.value', string='Value')

    @api.onchange('wizard_id', 'attribute_id')
    def _onchange_attribute_id(self):
        """Update available values when attribute changes"""
        self.attribute_value_id = False
