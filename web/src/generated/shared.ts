// SPDX-License-Identifier: AGPL-3.0-or-later
// Written by scripts/export_web.py from src/kaleta. Do not edit.

export const brand = {
  "primary": "#B4591F",
  "secondary": "#6B6353",
  "accent": "#DE7B45",
  "positive": "#36684D",
  "negative": "#A44631",
  "info": "#9A4E1F",
  "warning": "#8A5A12",
  "dark": "#201F1A",
  "dark-page": "#171613"
} as const;

export const navPinned = [
  {
    "icon": "dashboard",
    "path": "/",
    "labelKey": "nav.dashboard"
  },
  {
    "icon": "auto_awesome",
    "path": "/wizard",
    "labelKey": "nav.wizard"
  }
] as const;

export const navGroups = [
  {
    "labelKey": "nav.group_capture",
    "collapsed": false,
    "items": [
      {
        "icon": "receipt_long",
        "path": "/transactions",
        "labelKey": "nav.transactions"
      },
      {
        "icon": "upload_file",
        "path": "/import",
        "labelKey": "nav.import"
      }
    ]
  },
  {
    "labelKey": "nav.group_monthly",
    "collapsed": false,
    "items": [
      {
        "icon": "bar_chart",
        "path": "/budgets",
        "labelKey": "nav.budgets"
      },
      {
        "icon": "calendar_month",
        "path": "/payment-calendar",
        "labelKey": "nav.payment_calendar"
      },
      {
        "icon": "event_available",
        "path": "/wizard/monthly-readiness",
        "labelKey": "nav.monthly_readiness"
      },
      {
        "icon": "subscriptions",
        "path": "/wizard/subscriptions",
        "labelKey": "nav.subscriptions"
      }
    ]
  },
  {
    "labelKey": "nav.group_plans",
    "collapsed": false,
    "items": [
      {
        "icon": "savings",
        "path": "/wizard/safety-funds",
        "labelKey": "nav.safety_funds"
      },
      {
        "icon": "redeem",
        "path": "/wizard/gifts",
        "labelKey": "nav.gifts"
      },
      {
        "icon": "handshake",
        "path": "/wizard/personal-loans",
        "labelKey": "nav.personal_loans"
      }
    ]
  },
  {
    "labelKey": "nav.group_insight",
    "collapsed": false,
    "items": [
      {
        "icon": "assessment",
        "path": "/reports",
        "labelKey": "nav.reports"
      },
      {
        "icon": "pie_chart",
        "path": "/net-worth",
        "labelKey": "nav.net_worth"
      },
      {
        "icon": "trending_up",
        "path": "/investments",
        "labelKey": "nav.investments"
      },
      {
        "icon": "insights",
        "path": "/forecast",
        "labelKey": "nav.forecast"
      },
      {
        "icon": "credit_card",
        "path": "/credit",
        "labelKey": "nav.credit"
      },
      {
        "icon": "calculate",
        "path": "/credit-calculator",
        "labelKey": "nav.credit_calculator"
      }
    ]
  },
  {
    "labelKey": "nav.group_setup",
    "collapsed": true,
    "items": [
      {
        "icon": "account_balance_wallet",
        "path": "/accounts",
        "labelKey": "nav.accounts"
      },
      {
        "icon": "account_balance",
        "path": "/institutions",
        "labelKey": "nav.institutions"
      },
      {
        "icon": "category",
        "path": "/categories",
        "labelKey": "nav.categories"
      },
      {
        "icon": "label",
        "path": "/tags",
        "labelKey": "nav.tags"
      },
      {
        "icon": "person_search",
        "path": "/payees",
        "labelKey": "nav.payees"
      },
      {
        "icon": "rule",
        "path": "/rules",
        "labelKey": "nav.rules"
      },
      {
        "icon": "cleaning_services",
        "path": "/housekeeping",
        "labelKey": "nav.housekeeping"
      },
      {
        "icon": "settings",
        "path": "/settings",
        "labelKey": "nav.settings"
      }
    ]
  }
] as const;

export const navExact = [
  "/",
  "/wizard"
] as const;

export const tabBar = [
  {
    "icon": "home",
    "path": "/",
    "labelKey": "nav.tab_home"
  },
  {
    "icon": "receipt_long",
    "path": "/transactions",
    "labelKey": "nav.tab_transactions"
  },
  {
    "icon": "add",
    "path": "/transactions?new=1",
    "labelKey": "nav.tab_add"
  },
  {
    "icon": "calendar_month",
    "path": "/payment-calendar",
    "labelKey": "nav.tab_plan"
  },
  {
    "icon": "menu",
    "path": null,
    "labelKey": "nav.tab_more"
  }
] as const;

export const portedPaths = [
  "/",
  "/accounts",
  "/budgets",
  "/categories",
  "/credit",
  "/credit-calculator",
  "/forecast",
  "/housekeeping",
  "/import",
  "/institutions",
  "/investments",
  "/net-worth",
  "/payees",
  "/payment-calendar",
  "/planned",
  "/reports",
  "/reports/budget-variance",
  "/reports/builder",
  "/reports/income-statement",
  "/reports/largest-transactions",
  "/reports/money-flow",
  "/reports/savings-rate",
  "/reports/spending-by-category",
  "/reports/top-merchants",
  "/reports/yoy",
  "/reports/ytd-summary",
  "/rules",
  "/settings/{tab}",
  "/tags",
  "/transactions",
  "/wizard",
  "/wizard/annual-review",
  "/wizard/budget-builder",
  "/wizard/gifts",
  "/wizard/monthly-readiness",
  "/wizard/pay-yourself",
  "/wizard/personal-loans",
  "/wizard/safety-funds",
  "/wizard/safety-funds/{fund_id}",
  "/wizard/scenarios",
  "/wizard/subscriptions",
  "/wizard/unplanned-radar"
] as const;

export const settingsTabs = [
  {
    "name": "general",
    "icon": "tune",
    "labelKey": "settings.tab_general",
    "ported": true
  },
  {
    "name": "appearance",
    "icon": "palette",
    "labelKey": "settings.tab_appearance",
    "ported": true
  },
  {
    "name": "features",
    "icon": "toggle_on",
    "labelKey": "settings.tab_features",
    "ported": true
  },
  {
    "name": "notifications",
    "icon": "notifications",
    "labelKey": "settings.tab_notifications",
    "ported": true
  },
  {
    "name": "privacy",
    "icon": "shield",
    "labelKey": "settings.tab_privacy",
    "ported": true
  },
  {
    "name": "import",
    "icon": "upload_file",
    "labelKey": "settings.tab_import",
    "ported": true
  },
  {
    "name": "data",
    "icon": "storage",
    "labelKey": "settings.tab_data",
    "ported": true
  },
  {
    "name": "security",
    "icon": "security",
    "labelKey": "settings.tab_security",
    "ported": true
  },
  {
    "name": "household",
    "icon": "group",
    "labelKey": "settings.tab_household",
    "ported": true
  },
  {
    "name": "history",
    "icon": "history",
    "labelKey": "settings.tab_history",
    "ported": true
  },
  {
    "name": "about",
    "icon": "info",
    "labelKey": "settings.tab_about",
    "ported": true
  }
] as const;

export const accountCurrencies = {
  "default": "PLN",
  "offered": [
    "PLN",
    "EUR",
    "USD",
    "GBP",
    "CHF",
    "JPY",
    "CZK",
    "HUF",
    "NOK",
    "SEK",
    "DKK"
  ]
} as const;

export const languages = [
  {
    "code": "en",
    "name": "English"
  },
  {
    "code": "pl",
    "name": "Polski"
  }
] as const;

export const preferenceChoices = {
  "pageSizes": [
    50,
    100,
    200,
    500
  ],
  "groupings": [
    "none",
    "week",
    "month"
  ],
  "upcomingDays": [
    0,
    7,
    30
  ],
  "autoMergeThreshold": {
    "min": 0.8,
    "max": 0.99
  }
} as const;

export const tagDefaults = {
  "color": "#42A5F5",
  "icon": "label"
} as const;

export const accountStaleDays = 35 as const;

export const institutionTypes = [
  "bank",
  "fintech",
  "credit_union",
  "broker",
  "insurance",
  "other"
] as const;

export const institutionDefaults = {
  "color": "#1976d2",
  "type": "bank"
} as const;

export const logoFile = {
  "suffixes": [
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp"
  ],
  "formats": "SVG, PNG, JPG, WEBP",
  "maxBytes": 2097152
} as const;

export const backupFile = {
  "suffixes": [
    ".zip"
  ],
  "formats": "ZIP",
  "maxBytes": 104857600
} as const;

export const clearConfirmation = "DELETE" as const;

export const passphraseMinLength = 12 as const;

export const apiTokenLabelMaxLength = 100 as const;
