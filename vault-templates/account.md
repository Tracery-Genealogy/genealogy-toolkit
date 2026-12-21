---
type: research_account
site: "[Site Name]"
url: "https://example.com"
login_url: "https://example.com/login"              # optional; omit when there is no login
status: public | free_account | paid_active | trial_active | institutional_access | lapsed | not_subscribed
account_owner: "[Name]"                              # optional; omit for public access
account_identity: "[email, username, or member ID]" # optional; private vault only; never credentials
access_until: YYYY-MM-DD                              # optional; last day of paid or trial access
renewal: none | manual | automatic | canceled        # optional
cost: "[amount and billing period]"                  # optional
access_checked: YYYY-MM-DD                            # expected for changeable access; optional for public sites
---

<!--
Lives in 03_Research_Accounts/<Site_Name>.md. A current, compact reference for
accessing and operating one research site.

Keep current access, stable coverage, durable site-specific mechanics, and
limitations that could cause wasted money or a false negative. The folder can
be shared by several vaults (one researcher, many families), so write for a
reader in any of them. Never record a
password. Family findings, searches performed, session history, research
targets, browser state, and transient UI details belong elsewhere. Rewrite
outdated guidance rather than appending a dated correction. Omit empty sections.
-->

# [Site Name]

> [One sentence describing the site's records, geographic scope, and principal capability. Keep it site-wide, not family-specific.]

## Access

<!-- Frontmatter is authoritative. Add only details that do not fit there: separate website/viewer logins, finite credits, institutional requirements, or an important account restriction. Current state only, no subscription history. -->

## Coverage

<!-- Jurisdictions, record types, date ranges, and important collection gaps. Stable site-wide facts only. -->

## Search and Navigation

<!-- The shortest reliable route: non-obvious syntax, collection identifiers, stable APIs, index behavior, and navigation traps. Omit ordinary click-by-click instructions. -->

## Images, Downloads, and Reuse

<!-- Durable download methods, resolution limits, file formats, and publication or reuse restrictions. Omit generic image-processing advice. -->

## Critical Limitations

<!-- Only constraints capable of causing expense or a false conclusion: finite allowances, incomplete indexing, undigitized holdings, CAPTCHA or onsite requirements, reuse restrictions, and misleading viewer behavior. -->
