"""Naukri.com DOM selectors — update here when the site changes."""

JOB_LIST_CONTAINER = (
    "div.srp-jobtuple-wrapper, "
    "article.jobTuple, "
    "div.srp-jobtuple-box, "
    "div.cust-job-tuple"
)

JOB_TITLE = "a.title, a.jobTitle, a.jtitle, h2 a, a[class*='title']"
JOB_COMPANY = "a.comp-name, a.subTitle, a.compName, span.comp-name, div.comp-name"
JOB_LOCATION = "span.locWdth, li.location, span.loc, div.loc"
JOB_EXPERIENCE = "span.expwdth, li.experience, span.exp"
JOB_SALARY = "span.salary, li.salary"
JOB_DESCRIPTION = "div.job-desc, div.row, span.ellipsis"
JOB_SKILLS = "ul.tags-gt li, div.tags li, span.tag"

NEXT_PAGE = (
    "a.fright.fs14.btn-secondary.br2, "
    "a.styles_btn-secondary__2AsIP, "
    "a[href*='pageNo='], "
    "div.styles_pages__v3kMj a:last-child"
)

EXTERNAL_APPLY_BUTTON = (
    "a:has-text('company site'), "
    "a:has-text('company website'), "
    "button:has-text('company site'), "
    "button:has-text('company website'), "
    "a:has-text('Apply on company'), "
    "button:has-text('Apply on company')"
)

APPLY_BUTTON = (
    "button:has-text('Apply'), "
    "a:has-text('Apply'), "
    "button:has-text('Quick Apply'), "
    "a.apply-button, "
    "button#apply-button"
)

LOGIN_INDICATORS = "a[id='login_Layer'], a.login-btn, div.login-section"
