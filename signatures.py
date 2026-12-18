CMS_SIGS = [
    ("Wix", r"wixstatic|parastorage"),
    ("Squarespace", r"squarespace\.com|sqsp\.net|static1\.squarespace"),
    ("Showit", r"showit\.co|showit\.com"),
    ("Webflow", r"website-files\.com|webflow\.io"),
    ("Shopify", r"myshopify|cdn\.shopify"),
    ("Framer", r"framerusercontent|framer\.website"),
    ("Duda", r"multiscreensite|dudaone|dudamobile"),
    ("GoDaddy", r"wsimg\.com|godaddy\.com/websites"),
    ("WordPress", r"wp-content|wp-includes|wp-json"),
]

WEDDING_CRM = [
    ("HoneyBook", r"honeybook\.com"),
    ("Dubsado", r"dubsado\.com"),
    ("Tripleseat", r"tripleseat"),
    ("iVvy", r"ivvy\.com"),
    ("Sonas", r"sonas\.io"),
    ("Tave", r"tave\.com|taveapp"),
    ("Planning Pod", r"planningpod"),
    ("Event Temple", r"eventtemple"),
    ("Perfect Venue", r"perfectvenue"),
    ("Aisle Planner", r"aisleplanner"),
    ("Sprout Studio", r"sproutstudio"),
    ("17hats", r"17hats"),
    ("VenueOps", r"venueops"),
    ("EventPro", r"eventpro\.net|(?:widget|script)[^\"']{0,60}eventpro|eventpro[^\"']{0,60}\.js"),
    ("Store Vantage", r"storevantage|store-vantage"),
]

GENERAL_CRM = [
    ("GoHighLevel", r"msgsndr\.com|leadconnectorhq\.com|gohighlevel\.com|lc-text-widget"),
    ("HubSpot", r"hsforms|hs-scripts|hubspot"),
    ("Zoho", r"zoho\.com|zohocrm"),
    ("Salesforce", r"force\.com|salesforce"),
    ("Pipedrive", r"pipedrive"),
    ("ActiveCampaign", r"activehosted|activecampaign"),
    ("Keap", r"infusionsoft|keap\.com"),
    ("vCita", r"vcita"),
    ("Calendly", r"calendly"),
    ("Cal.com", r"(?<![\w.-])(?:app\.)?cal\.com/"),
    ("Acuity", r"acuityscheduling"),
    ("SimplyBook", r"simplybook"),
    ("Checkfront", r"checkfront"),
    ("FareHarbor", r"fareharbor"),
    ("Peek Pro", r"peekpro"),
    ("ResDiary", r"resdiary"),
    ("OpenTable", r"opentable\.com|otstatic\.com|data-ot-"),
    ("Tock", r"exploretock"),
]

ANALYTICS = [
    ("Google Analytics/GTM", r"googletagmanager\.com|google-analytics\.com|gtag\(|gtm-"),
    ("Meta Pixel", r"connect\.facebook\.net|fbq\("),
    ("TikTok Pixel", r"analytics\.tiktok\.com|ttq\.load"),
    ("Pinterest Tag", r"pintrk|ct\.pinterest\.com"),
    ("Microsoft Clarity", r"clarity\.ms"),
    ("Hotjar", r"hotjar"),
]

FLOOR_PLANNERS = [
    ("Social Tables", r"socialtables"),
    ("Prismm / Allseated", r"allseated|prismm"),
    ("Planning Pod", r"planningpod"),
    ("Aisle Planner", r"aisleplanner"),
    ("PerfectTablePlan", r"perfecttableplan"),
    ("EventDraw", r"eventdraw"),
]

