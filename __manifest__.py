# -*- coding: utf-8 -*-
{
    'name': 'CRM Opportunity Product Management',
    'summary': 'Manage products and quotations directly from CRM opportunities',
    'description': """
                           This module enhances CRM opportunities by allowing you to:
                           - Add products directly to CRM opportunities
                           - Convert opportunity lines into sale order lines with a single click
                           - Manage quotations and products seamlessly within the CRM
                           - Track product-related details and pricing directly in the opportunity
                           
                           Key Features:
                           - Product Association: Link products directly to CRM opportunities
                           - Product Details: View and manage product information within opportunities
                           - Integration: Seamless integration with Odoo's CRM and Product modules
                           - Tracking: Enhanced tracking of opportunity-related products
                           - Reporting: Generate reports based on opportunity products
                           """,
    'version': '1.5',
    'author': 'Digital Integrated Transformation Solutions (DigitsCode)',
    'maintainer': 'Digital Integrated Transformation Solutions (DigitsCode)',
    'website': 'https://www.digitscode.com',
    'email': 'info@digitscode.com',
    'company': 'Digital Integrated Transformation Solutions (DigitsCode)',
    'license': 'OPL-1',
    'category': 'Sales/CRM',
    'depends': [
        'base',
        'sale_crm',
        'sale',
        'product',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/crm_lead_line_view.xml',
        'views/sale_order_views.xml',
        'wizard/product_configurator_views.xml',
    ],
    'images': [
        'static/description/banner.png',
    ],
    'price': 0.0,
    'currency': 'USD',
    'installable': True,
    'auto_install': False,
    'application': False,
}