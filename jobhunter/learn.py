"""Study plan: free courses and certifications for the skills job listings ask for that aren't on your resume.

Shown under the skills heat map, using the same jobs and filters, so the two always agree. Skills are ranked
by how many of your jobs ask for them; certifications are ranked by how many jobs they'd cover in total.

Costs and hours are rough. Prices were last looked up in December 2026; check the provider's page before
paying. "Check links" on the page tests every link from your computer.
"""
import concurrent.futures as cf
import html
import json
import os
import urllib.parse
import urllib.request

CHECKED = "Dec 2026"

# Courses and certifications. kind: "course" (learn it) or "cert" (prove it).
# cost: rough US price; hours: rough study time for someone already working in IT support.
R = {
    # Linux and scripting
    "lfs101": ("course", "Linux Foundation: Introduction to Linux (LFS101)", "https://training.linuxfoundation.org/training/introduction-to-linux/", "Free", "about 60 hrs"),
    "tlcl": ("course", "The Linux Command Line (free book)", "https://linuxcommand.org/tlcl.php", "Free", "about 20 hrs"),
    "overthewire": ("course", "OverTheWire Bandit (hands-on command-line practice)", "https://overthewire.org/wargames/bandit/", "Free", "about 10 hrs"),
    "lpi_le": ("cert", "LPI Linux Essentials", "https://www.lpi.org/our-certifications/linux-essentials-overview/", "about $120", "3 to 4 weeks"),
    "linuxplus": ("cert", "CompTIA Linux+", "https://www.comptia.org/en-us/certifications/linux/", "about $399", "2 to 3 months"),
    "ps_learn": ("course", "Microsoft Learn: PowerShell modules", "https://learn.microsoft.com/en-us/training/powershell/", "Free", "about 10 hrs"),
    "atbs": ("course", "Automate the Boring Stuff with Python (free book)", "https://automatetheboringstuff.com/", "Free", "about 30 hrs"),
    "py4e": ("course", "Python for Everybody", "https://www.py4e.com/", "Free", "about 40 hrs"),
    "pcep": ("cert", "Python Institute PCEP (entry-level Python)", "https://pythoninstitute.org/pcep", "about $59", "4 to 6 weeks"),
    "fcc_js": ("course", "freeCodeCamp: JavaScript Algorithms and Data Structures", "https://www.freecodecamp.org/learn", "Free (free certificate)", "about 300 hrs for the full track; 20 hrs for basics"),
    "fcc_web": ("course", "freeCodeCamp: Responsive Web Design", "https://www.freecodecamp.org/learn", "Free (free certificate)", "about 30 hrs for basics"),
    "mdn": ("course", "MDN Learn web development", "https://developer.mozilla.org/en-US/docs/Learn_web_development", "Free", "about 20 hrs"),
    "git_book": ("course", "Pro Git (free book) + GitHub Skills", "https://skills.github.com/", "Free", "about 8 hrs"),
    "gh_found": ("cert", "GitHub Foundations", "https://resources.github.com/learn/certifications/", "about $99", "2 to 3 weeks"),
    # Data
    "sqlbolt": ("course", "SQLBolt interactive lessons", "https://sqlbolt.com/", "Free", "about 6 hrs"),
    "khan_sql": ("course", "Khan Academy: Intro to SQL", "https://www.khanacademy.org/computing/computer-programming/sql", "Free", "about 10 hrs"),
    "excel_ms": ("course", "Microsoft Excel video training", "https://support.microsoft.com/en-us/excel", "Free", "about 10 hrs"),
    "mos_excel": ("cert", "Microsoft Office Specialist: Excel Associate", "https://learn.microsoft.com/en-us/credentials/certifications/mos-excel-2019/", "about $100", "3 to 4 weeks"),
    "pl300": ("cert", "Microsoft Power BI Data Analyst (PL-300)", "https://learn.microsoft.com/en-us/credentials/certifications/data-analyst-associate/", "about $165", "1 to 2 months"),
    "tableau_learn": ("course", "Tableau free training videos", "https://www.tableau.com/learn/training", "Free", "about 10 hrs"),
    "looker_learn": ("course", "Google Cloud Skills Boost: Looker courses", "https://www.cloudskillsboost.google/", "Free (some labs use credits)", "about 8 hrs"),
    "postman_learn": ("course", "Postman Academy (API basics, free badge)", "https://academy.postman.com/", "Free (free badge)", "about 6 hrs"),
    # Cloud
    "aws_sb": ("course", "AWS Skill Builder: Cloud Practitioner Essentials", "https://skillbuilder.aws/", "Free", "about 6 hrs"),
    "aws_ccp": ("cert", "AWS Certified Cloud Practitioner", "https://aws.amazon.com/certification/certified-cloud-practitioner/", "$100", "2 to 4 weeks"),
    "ms_learn_az": ("course", "Microsoft Learn: Azure Fundamentals path", "https://learn.microsoft.com/en-us/training/azure/", "Free", "about 10 hrs"),
    "az900": ("cert", "Microsoft Azure Fundamentals (AZ-900)", "https://learn.microsoft.com/en-us/credentials/certifications/azure-fundamentals/", "about $99", "2 to 3 weeks"),
    "gcsb": ("course", "Google Cloud Skills Boost", "https://www.cloudskillsboost.google/", "Free (some labs use credits)", "about 10 hrs"),
    "gcp_cdl": ("cert", "Google Cloud Digital Leader", "https://cloud.google.com/learn/certification/cloud-digital-leader", "about $99", "2 to 4 weeks"),
    "docker_start": ("course", "Docker: Get started guide", "https://docs.docker.com/get-started/", "Free", "about 6 hrs"),
    "lfs158": ("course", "Linux Foundation: Introduction to Kubernetes (LFS158)", "https://training.linuxfoundation.org/training/introduction-to-kubernetes/", "Free", "about 15 hrs"),
    "kcna": ("cert", "Kubernetes and Cloud Native Associate (KCNA)", "https://training.linuxfoundation.org/certification/kubernetes-cloud-native-associate/", "about $250", "1 to 2 months"),
    "tf_learn": ("course", "HashiCorp Developer: Terraform tutorials", "https://developer.hashicorp.com/terraform/tutorials", "Free", "about 10 hrs"),
    "tf_assoc": ("cert", "HashiCorp Terraform Associate", "https://www.hashicorp.com/en/certification/terraform-associate", "about $70", "3 to 4 weeks"),
    "gh_actions": ("course", "GitHub Skills: GitHub Actions courses", "https://skills.github.com/", "Free", "about 4 hrs"),
    # Microsoft 365, identity and devices
    "ms_learn_m365": ("course", "Microsoft Learn: Microsoft 365 training", "https://learn.microsoft.com/en-us/training/m365/", "Free", "about 10 hrs"),
    "ms900": ("cert", "Microsoft 365 Fundamentals (MS-900)", "https://learn.microsoft.com/en-us/credentials/certifications/microsoft-365-fundamentals/", "about $99", "2 to 3 weeks"),
    "md102": ("cert", "Microsoft 365 Endpoint Administrator (MD-102)", "https://learn.microsoft.com/en-us/credentials/certifications/modern-desktop/", "about $165", "1 to 2 months"),
    "sc300": ("cert", "Microsoft Identity and Access Administrator (SC-300)", "https://learn.microsoft.com/en-us/credentials/certifications/identity-and-access-administrator/", "about $165", "1 to 2 months"),
    "sc900": ("cert", "Microsoft Security, Compliance and Identity Fundamentals (SC-900)", "https://learn.microsoft.com/en-us/credentials/certifications/security-compliance-and-identity-fundamentals/", "about $99", "2 to 3 weeks"),
    "ms102": ("cert", "Microsoft 365 Administrator (MS-102)", "https://learn.microsoft.com/en-us/credentials/certifications/m365-administrator-expert/", "about $165", "2 to 3 months"),
    "ms_learn_ws": ("course", "Microsoft Learn: Windows Server training", "https://learn.microsoft.com/en-us/training/windows-server/", "Free", "about 15 hrs"),
    "okta_learn": ("course", "Okta Learning (free on-demand courses)", "https://learning.okta.com/", "Free", "about 8 hrs"),
    "okta_pro": ("cert", "Okta Certified Professional", "https://www.okta.com/services/training/", "about $250", "1 month"),
    "jamf_100": ("course", "Jamf 100 Course (free, online)", "https://www.jamf.com/training/", "Free", "about 8 hrs"),
    "jamf_170": ("cert", "Jamf Certified Associate (Jamf 170)", "https://www.jamf.com/training/", "Free online course and exam", "1 to 2 weeks"),
    "apple_it": ("course", "Apple Platform Deployment and Support training", "https://it-training.apple.com/", "Free", "about 10 hrs"),
    "vmware_learn": ("course", "VMware (Broadcom) free hands-on labs", "https://labs.hol.vmware.com/", "Free", "about 6 hrs"),
    "citrix_learn": ("course", "Citrix Education free courses", "https://www.citrix.com/learning/", "Free", "about 6 hrs"),
    # Help desk tools
    "zendesk_tr": ("course", "Zendesk Training (free agent and admin courses)", "https://training.zendesk.com/", "Free", "about 6 hrs"),
    "zendesk_cert": ("cert", "Zendesk Support Administrator Expert", "https://training.zendesk.com/", "about $100", "2 to 3 weeks"),
    "freshdesk_tr": ("course", "Freshworks Academy (Freshdesk)", "https://www.freshworks.com/freshdesk/", "Free", "about 4 hrs"),
    "snow_learn": ("course", "ServiceNow University (free courses + personal dev instance)", "https://learning.servicenow.com/", "Free", "about 15 hrs"),
    "snow_csa": ("cert", "ServiceNow Certified System Administrator", "https://learning.servicenow.com/", "about $300", "1 to 2 months"),
    "atl_uni": ("course", "Atlassian University (Jira, Jira Service Management, Confluence)", "https://university.atlassian.com/", "Free courses", "about 6 hrs"),
    "atl_cert": ("cert", "Atlassian Certified Jira Service Management or Jira Administrator", "https://university.atlassian.com/", "about $200 to $250", "1 to 2 months"),
    "trailhead": ("course", "Salesforce Trailhead (free, hands-on)", "https://trailhead.salesforce.com/", "Free", "about 15 hrs"),
    "sf_admin": ("cert", "Salesforce Certified Administrator", "https://trailhead.salesforce.com/credentials/administrator", "about $200", "2 to 3 months"),
    "hubspot_acad": ("course", "HubSpot Academy (free courses and certificates)", "https://academy.hubspot.com/", "Free (free certificates)", "about 5 hrs"),
    "intercom_acad": ("course", "Intercom Academy", "https://www.intercom.com/academy", "Free", "about 4 hrs"),
    "cw_uni": ("course", "ConnectWise University", "https://university.connectwise.com/", "Free with a partner account", "about 6 hrs"),
    "kcs": ("course", "Consortium for Service Innovation: KCS v6 practices guide", "https://library.serviceinnovation.org/KCS/KCS_v6/KCS_v6_Practices_Guide", "Free", "about 6 hrs"),
    "gdtw": ("course", "Google Technical Writing courses", "https://developers.google.com/tech-writing", "Free", "about 6 hrs"),
    # Networking and security
    "messer": ("course", "Professor Messer free video courses (A+, Network+, Security+)", "https://www.professormesser.com/", "Free", "about 20 to 40 hrs per course"),
    "aplus": ("cert", "CompTIA A+ (two exams)", "https://www.comptia.org/en-us/certifications/a/", "about $274 per exam", "2 to 3 months"),
    "netplus": ("cert", "CompTIA Network+", "https://www.comptia.org/en-us/certifications/network/", "about $399", "2 to 3 months"),
    "secplus": ("cert", "CompTIA Security+", "https://www.comptia.org/en-us/certifications/security/", "about $439", "2 to 3 months"),
    "ccna_nc": ("course", "Cisco Networking Academy: Networking Basics", "https://www.netacad.com/", "Free", "about 20 hrs"),
    "ccna": ("cert", "Cisco CCNA", "https://www.cisco.com/site/us/en/learn/training-certifications/certifications/enterprise/ccna/index.html", "about $300", "3 to 6 months"),
    "isc2_cc": ("cert", "ISC2 Certified in Cybersecurity (CC)", "https://www.isc2.org/certifications/cc", "about $199 (the free program ended in 2026)", "1 to 2 months"),
    "splunk_edu": ("course", "Splunk free eLearning", "https://education.splunk.com/", "Free", "about 10 hrs"),
    "splunk_user": ("cert", "Splunk Core Certified User", "https://www.splunk.com/en_us/training/certification-track/splunk-core-certified-user.html", "about $130", "3 to 4 weeks"),
    "datadog_lc": ("course", "Datadog Learning Center", "https://learn.datadoghq.com/", "Free", "about 6 hrs"),
    "grafana_learn": ("course", "Grafana Labs tutorials", "https://grafana.com/tutorials/", "Free", "about 4 hrs"),
    "elastic_learn": ("course", "Elastic free training", "https://www.elastic.co/training/free", "Free", "about 6 hrs"),
    "pd_uni": ("course", "PagerDuty University", "https://university.pagerduty.com/", "Free", "about 3 hrs"),
    "nist_csf": ("course", "NIST Cybersecurity Framework quick start", "https://www.nist.gov/cyberframework", "Free", "about 4 hrs"),
    "soc2_aicpa": ("course", "AICPA: SOC 2 overview", "https://www.aicpa-cima.com/topic/audit-assurance/audit-and-assurance-greater-than-soc-2", "Free to read", "about 2 hrs"),
    "hipaa_hhs": ("course", "HHS: HIPAA for professionals", "https://www.hhs.gov/hipaa/for-professionals/index.html", "Free to read", "about 3 hrs"),
    "gdpr_info": ("course", "GDPR text and guides (gdpr.eu)", "https://gdpr.eu/", "Free to read", "about 3 hrs"),
    "pci_ssc": ("course", "PCI Security Standards Council document library", "https://www.pcisecuritystandards.org/document_library/", "Free to read", "about 3 hrs"),
    "fedramp": ("course", "FedRAMP training", "https://www.fedramp.gov/training/", "Free", "about 4 hrs"),
    "iso_learn": ("course", "ISO 27001 overview (iso.org)", "https://www.iso.org/standard/27001", "Free overview", "about 2 hrs"),
    "crowd_uni": ("course", "CrowdStrike University (needs an employer account; start with free Falcon intro videos)", "https://www.crowdstrike.com/en-us/services/training/", "Varies", "about 4 hrs"),
    "s1_learn": ("course", "SentinelOne free product training", "https://www.sentinelone.com/", "Free", "about 4 hrs"),
    "google_cyber": ("course", "Google Cybersecurity Certificate (Coursera)", "https://www.coursera.org/professional-certificates/google-cybersecurity", "about $49 a month (financial aid available)", "about 6 months part time"),
    "google_it": ("course", "Google IT Support Certificate (Coursera)", "https://www.coursera.org/professional-certificates/google-it-support", "about $49 a month (financial aid available)", "3 to 6 months part time"),
    # Ways of working
    "itil4": ("cert", "ITIL 4 Foundation (PeopleCert)", "https://www.peoplecert.org/browse-certifications/it-governance-and-service-management/ITIL-1/itil-4-foundation-2565", "about $400 to $600 with exam", "3 to 4 weeks"),
    "scrum_guide": ("course", "The Scrum Guide + Scrum.org open assessments", "https://www.scrum.org/resources/scrum-guide", "Free", "about 4 hrs"),
    "psm1": ("cert", "Professional Scrum Master I (PSM I)", "https://www.scrum.org/assessments/professional-scrum-master-i-certification", "$200", "2 to 3 weeks"),
    "pmp": ("cert", "PMP (Project Management Professional)", "https://www.pmi.org/certifications/project-management-pmp", "about $405 to $575", "3 to 6 months"),
    "capm": ("cert", "CAPM (Certified Associate in Project Management)", "https://www.pmi.org/certifications/certified-associate-capm", "about $225 to $300", "1 to 2 months"),
    "gainsight": ("course", "Gainsight Customer Success courses (Pulse Academy)", "https://www.gainsight.com/", "Some free", "about 6 hrs"),
    "duolingo": ("course", "Duolingo (Spanish)", "https://www.duolingo.com/", "Free", "ongoing"),
    # Other fields
    "skillshop": ("course", "Google Skillshop (Google Ads and Analytics, free certifications)", "https://skillshop.withgoogle.com/", "Free (free certificates)", "about 6 hrs"),
    "seo_guide": ("course", "Google Search Central: SEO starter guide", "https://developers.google.com/search/docs/fundamentals/seo-starter-guide", "Free", "about 3 hrs"),
    "google_da": ("course", "Google Data Analytics Certificate (Coursera)", "https://www.coursera.org/professional-certificates/google-data-analytics", "about $49 a month (financial aid available)", "about 6 months part time"),
    "google_ux": ("course", "Google UX Design Certificate (Coursera)", "https://www.coursera.org/professional-certificates/google-ux-design", "about $49 a month (financial aid available)", "about 6 months part time"),
    "figma_learn": ("course", "Figma Learn", "https://help.figma.com/hc/en-us/categories/360002051613", "Free", "about 6 hrs"),
    "qb_pro": ("cert", "QuickBooks Online ProAdvisor certification", "https://quickbooks.intuit.com/accountants/training-certification/", "Free", "2 to 3 weeks"),
    "osha10": ("cert", "OSHA 10-Hour Outreach card (authorized online trainers)", "https://www.osha.gov/training/outreach", "about $60 to $90", "10 hrs"),
    "redcross": ("cert", "American Red Cross CPR / BLS", "https://www.redcross.org/take-a-class", "about $70 to $120", "1 day"),
    "servsafe": ("cert", "ServSafe Food Handler", "https://www.servsafe.com/", "about $15", "2 hrs"),
    "sixsigma": ("course", "Six Sigma Yellow Belt (free course from CSSC)", "https://www.sixsigmacouncil.org/six-sigma-yellow-belt-certification/", "Free course, small exam fee", "about 10 hrs"),
    "ms_learn_office": ("course", "Microsoft 365 training (Word, Excel, Outlook)", "https://support.microsoft.com/en-us/training", "Free", "about 10 hrs"),
}

# Skills from the Fit vocabulary -> (resource keys, tip). Skills not here get a "search for it" link.
SKILLS = {
    "linux": (["lfs101", "tlcl", "lpi_le", "linuxplus"], ""),
    "bash": (["tlcl", "overthewire", "lpi_le"], ""),
    "powershell": (["ps_learn"], "Build a small script that does a real help desk task (reset a password, list stale accounts) and put it on GitHub."),
    "python": (["py4e", "atbs", "pcep"], "A small script on GitHub shows this better than a certificate."),
    "javascript": (["fcc_js", "mdn"], ""),
    "html": (["fcc_web", "mdn"], ""),
    "css": (["fcc_web", "mdn"], ""),
    "git": (["git_book", "gh_found"], ""),
    "sql": (["sqlbolt", "khan_sql"], ""),
    "json": (["mdn", "postman_learn"], ""),
    "api": (["postman_learn"], ""),
    "rest": (["postman_learn"], ""),
    "graphql": (["postman_learn"], ""),
    "postman": (["postman_learn"], ""),
    "excel": (["excel_ms", "mos_excel"], ""),
    "tableau": (["tableau_learn"], ""),
    "looker": (["looker_learn"], ""),
    "power bi": (["pl300"], ""),
    "aws": (["aws_sb", "aws_ccp"], ""),
    "aws certified": (["aws_sb", "aws_ccp"], ""),
    "azure": (["ms_learn_az", "az900"], ""),
    "gcp": (["gcsb", "gcp_cdl"], ""),
    "google cloud": (["gcsb", "gcp_cdl"], ""),
    "docker": (["docker_start", "kcna"], ""),
    "kubernetes": (["lfs158", "kcna"], ""),
    "terraform": (["tf_learn", "tf_assoc"], ""),
    "ci/cd": (["gh_actions"], ""),
    "microsoft 365": (["ms_learn_m365", "ms900", "ms102"], ""),
    "office 365": (["ms_learn_m365", "ms900"], ""),
    "exchange online": (["ms_learn_m365", "ms102"], ""),
    "google workspace": (["gcsb"], "Google Workspace Administrator training is in Cloud Skills Boost."),
    "intune": (["ms_learn_m365", "md102"], ""),
    "sccm": (["ms_learn_m365", "md102"], ""),
    "group policy": (["ms_learn_ws", "md102"], ""),
    "active directory": (["ms_learn_ws", "sc300"], ""),
    "windows server": (["ms_learn_ws"], ""),
    "azure ad": (["sc900", "sc300"], ""),
    "entra id": (["sc900", "sc300"], ""),
    "okta": (["okta_learn", "okta_pro"], ""),
    "sso": (["okta_learn", "sc300"], ""),
    "saml": (["okta_learn", "sc300"], ""),
    "scim": (["okta_learn", "okta_pro"], ""),
    "mfa": (["okta_learn", "sc900", "secplus"], ""),
    "jamf": (["jamf_100", "jamf_170"], ""),
    "mdm": (["jamf_100", "md102"], ""),
    "macos": (["apple_it", "jamf_100"], ""),
    "vmware": (["vmware_learn"], ""),
    "citrix": (["citrix_learn"], ""),
    "zendesk": (["zendesk_tr", "zendesk_cert"], ""),
    "freshdesk": (["freshdesk_tr"], ""),
    "servicenow": (["snow_learn", "snow_csa"], ""),
    "jira": (["atl_uni", "atl_cert"], ""),
    "jira service management": (["atl_uni", "atl_cert"], ""),
    "confluence": (["atl_uni"], ""),
    "salesforce": (["trailhead", "sf_admin"], ""),
    "hubspot": (["hubspot_acad"], ""),
    "intercom": (["intercom_acad"], ""),
    "connectwise": (["cw_uni"], ""),
    "autotask": ([], "Autotask (Datto) training needs a partner login; mention any PSA tool you've used."),
    "knowledge base": (["kcs"], ""),
    "technical writing": (["gdtw"], ""),
    "networking": (["ccna_nc", "messer", "netplus"], ""),
    "tcp/ip": (["ccna_nc", "messer", "netplus"], ""),
    "dns": (["messer", "netplus"], ""),
    "dhcp": (["messer", "netplus"], ""),
    "vpn": (["messer", "netplus"], ""),
    "firewall": (["messer", "netplus", "secplus"], ""),
    "load balancer": (["aws_sb", "netplus"], ""),
    "ssl": (["messer", "secplus"], ""),
    "tls": (["messer", "secplus"], ""),
    "ccna": (["ccna_nc", "ccna"], ""),
    "comptia": (["messer", "aplus", "netplus", "secplus"], ""),
    "a+": (["messer", "google_it", "aplus"], ""),
    "network+": (["messer", "netplus"], ""),
    "security+": (["messer", "secplus"], ""),
    "cissp": ([], "CISSP needs 5 years of security work; ISC2 CC or Security+ come first."),
    "siem": (["splunk_edu", "splunk_user", "secplus"], ""),
    "splunk": (["splunk_edu", "splunk_user"], ""),
    "datadog": (["datadog_lc"], ""),
    "grafana": (["grafana_learn"], ""),
    "kibana": (["elastic_learn"], ""),
    "elasticsearch": (["elastic_learn"], ""),
    "new relic": ([], "New Relic University has free courses with a free account."),
    "pagerduty": (["pd_uni"], ""),
    "edr": (["crowd_uni", "s1_learn", "secplus"], ""),
    "crowdstrike": (["crowd_uni"], ""),
    "sentinelone": (["s1_learn"], ""),
    "vulnerability management": (["google_cyber", "secplus", "isc2_cc"], ""),
    "incident response": (["google_cyber", "secplus", "isc2_cc"], ""),
    "nist": (["nist_csf", "isc2_cc"], ""),
    "soc 2": (["soc2_aicpa"], ""),
    "iso 27001": (["iso_learn"], ""),
    "hipaa": (["hipaa_hhs"], ""),
    "pci": (["pci_ssc"], ""),
    "gdpr": (["gdpr_info"], ""),
    "fedramp": (["fedramp"], ""),
    "itil": (["itil4"], ""),
    "sla": (["itil4"], "Often a wording gap: say how you met response or resolution targets."),
    "escalation": ([], "Usually a wording gap: describe how you escalated issues to engineering."),
    "on-call": ([], "Usually a wording gap: mention any after-hours or on-call support you did."),
    "root cause analysis": (["itil4"], "Often a wording gap: describe a problem you traced to its root cause."),
    "agile": (["scrum_guide", "psm1"], ""),
    "scrum": (["scrum_guide", "psm1"], ""),
    "pmp": (["capm", "pmp"], "PMP needs 3 to 5 years leading projects; CAPM is the entry-level step."),
    "project management": (["capm"], "If you hold CompTIA Project+, this is a wording gap: put it on your resume."),
    "account management": ([], "Usually a wording gap: describe accounts you looked after and renewals or upsells you helped with."),
    "customer success": (["gainsight", "hubspot_acad"], ""),
    "onboarding": ([], "Usually a wording gap: describe customers you onboarded or trained."),
    "implementation": ([], "Usually a wording gap: describe software you rolled out for customers."),
    "training": ([], "Usually a wording gap: describe people you trained or docs you wrote."),
    "bilingual": (["duolingo"], "Most listings need real fluency; skip unless you already speak the language."),
    "spanish": (["duolingo"], "Most listings need real fluency; skip unless you already speak the language."),
    "google analytics": (["skillshop"], ""),
    "google ads": (["skillshop"], ""),
    "seo": (["seo_guide", "skillshop"], ""),
    "digital marketing": (["skillshop", "hubspot_acad"], ""),
    "email marketing": (["hubspot_acad"], ""),
    "content marketing": (["hubspot_acad"], ""),
    "data analysis": (["google_da", "sqlbolt"], ""),
    "data visualization": (["tableau_learn", "pl300"], ""),
    "ux": (["google_ux", "figma_learn"], ""),
    "user research": (["google_ux"], ""),
    "figma": (["figma_learn"], ""),
    "quickbooks": (["qb_pro"], ""),
    "osha": (["osha10"], ""),
    "cpr": (["redcross"], ""),
    "bls": (["redcross"], ""),
    "food safety": (["servsafe"], ""),
    "servsafe": (["servsafe"], ""),
    "six sigma": (["sixsigma"], ""),
    "lean": (["sixsigma"], ""),
    "microsoft office": (["ms_learn_office", "mos_excel"], ""),
    "github actions": (["gh_actions"], ""),
    "incident management": (["itil4"], ""),
    "change management": (["itil4"], ""),
    "cisco": (["ccna_nc", "ccna"], ""),
    "cysa+": (["messer"], "CySA+ is CompTIA's analyst certification; Security+ usually comes first."),
    "gainsight": (["gainsight"], ""),
    "crm": (["trailhead", "hubspot_acad"], ""),
    "scrum": (["scrum_guide", "psm1"], ""),
}


def resources(skill):
    keys, tip = SKILLS.get(skill, ([], ""))
    return [dict(key=k, kind=R[k][0], name=R[k][1], url=R[k][2], cost=R[k][3], hours=R[k][4]) for k in keys if k in R], tip


def search_link(skill):
    return "https://www.google.com/search?q=" + urllib.parse.quote(f"{skill} free course certification")


def _level(fit):
    return 3 if fit >= 75 else 2 if fit >= 55 else 1 if fit >= 35 else 0


def boost(gaps):
    """For each missing skill: how many jobs would move up a Fit label (Stretch, Fair, Good, Strong) if you had it.

    gaps: list of gap_analysis results ({"matched", "missing", "flags", "fit"}).
    """
    out = {}
    for g in gaps:
        asked = len(g["matched"]) + len(g["missing"])
        if not asked:
            continue
        for s in set(g["missing"]):
            new_fit = max(0, min(100, round(100 * (len(g["matched"]) + 1) / asked) - 10 * len(g["flags"])))
            if _level(new_fit) > _level(g["fit"]):
                out[s] = out.get(s, 0) + 1
    return out


def rank(gaps):
    """Missing skills by how many jobs ask for them: [(skill, jobs)], most first."""
    counts = {}
    for g in gaps:
        for s in set(g["missing"]):
            counts[s] = counts.get(s, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def cert_cover(gaps, skip=()):
    """Certifications by how many of your jobs they'd help: a job counts once if it's missing any skill the cert covers.

    Returns [(resource key, jobs, [skills covered])], most jobs first.
    """
    covers = {}
    for skill, (keys, _) in SKILLS.items():
        for k in keys:
            if k in R and R[k][0] == "cert":
                covers.setdefault(k, set()).add(skill)
    out = []
    for k, skills in covers.items():
        skills = skills - set(skip)
        jobs = sum(1 for g in gaps if skills & set(g["missing"]))
        if jobs:
            hit = sorted({s for g in gaps for s in g["missing"] if s in skills})
            out.append((k, jobs, hit))
    return sorted(out, key=lambda x: (-x[1], R[x[0]][1]))


def load_marks(path):
    """Your Learning / Done marks: {skill: "learning" | "done"} from learning.json next to the app."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if v in ("learning", "done")}
    except (OSError, ValueError, AttributeError):
        return {}


def save_marks(path, marks):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(marks, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def _check_one(url, ua):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": ua}, method="GET")
        with urllib.request.urlopen(req, timeout=15) as r:
            return url, r.status < 400, r.status
    except urllib.error.HTTPError as e:
        # Some sites refuse scripted visits (403/405/429) but work fine in a browser.
        return url, e.code in (401, 403, 405, 429), e.code
    except Exception as e:
        return url, False, type(e).__name__


def check_links(ua="Mozilla/5.0 (Job Hunter link check)"):
    """Visit every link once. Returns [(name, url, problem)] for the ones that look broken."""
    urls = {}
    for k, (_, name, url, _, _) in R.items():
        urls.setdefault(url, name)
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda u: _check_one(u, ua), urls))
    return [(urls[u], u, code) for u, ok, code in res if not ok]


CSS = """table.study{border-collapse:collapse;width:100%;font-size:14px}table.study td,table.study th{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}
table.study th{font-size:13px;color:var(--mute);font-weight:600}table.study ul{margin:0;padding-left:18px}table.study li{margin:2px 0}
.kind{font-size:11px;text-transform:uppercase;letter-spacing:.04em;border-radius:4px;padding:0 5px;margin-right:4px;border:1px solid var(--line);color:var(--mute)}
.kind.cert{border-color:var(--acc);color:var(--acc)}.free{color:var(--acc);font-weight:600}
.lmark{font-size:12px;border-radius:999px;padding:1px 8px;font-weight:600}.lmark.learning{background:color-mix(in srgb,var(--warn) 25%,var(--card))}
.lmark.done{background:var(--acc2);color:var(--acc)}table.study tr.done td{opacity:.65}
table.study .btns{margin-top:6px}table.study .btns button{font-size:12px;padding:3px 8px}
@media (max-width:700px){table.study thead{display:none}table.study tr{display:block;border-bottom:1px solid var(--line);padding:6px 0}
table.study td{display:block;border:0;padding:4px 0}}
"""


def _res_html(items, tip, skill):
    esc = html.escape
    lis = "".join(
        f'<li><span class="kind {r["kind"]}">{"Cert" if r["kind"] == "cert" else "Learn"}</span>'
        f'<a href="{esc(r["url"])}" target="_blank" rel="noopener">{esc(r["name"])}</a> '
        f'<span class="mute">· <span class="{"free" if r["cost"].startswith("Free") else ""}">{esc(r["cost"])}</span> · {esc(r["hours"])}</span></li>'
        for r in items)
    if not items:
        lis = (f'<li><a href="{esc(search_link(skill))}" target="_blank" rel="noopener">Search for free courses</a> '
               f'<span class="mute">(no picked resource yet; add one in jobhunter/learn.py)</span></li>')
    return f"<ul>{lis}</ul>" + (f'<div class="mute" style="font-size:13px;margin-top:4px">{esc(tip)}</div>' if tip else "")


def section(gaps, pretty, marks, back, total_jobs, have=()):
    """The study plan, shown under the heat map.

    gaps: gap_analysis results for the jobs the heat map uses. pretty: skill -> display name.
    marks: {skill: learning|done}. have: skills you've ticked (shown as done).
    """
    esc = html.escape
    ranked = rank(gaps)
    if not ranked:
        return ""
    have = set(have)
    wording = [(s, n) for s, n in ranked if s in have and marks.get(s) != "done"]
    ranked = [(s, n) for s, n in ranked if s not in have or marks.get(s) == "done"]
    up = boost(gaps)
    rows = []
    for skill, n in ranked[:40]:
        items, tip = resources(skill)
        mark = marks.get(skill, "")
        badge = (f' <span class="lmark {mark}">{"Learning" if mark == "learning" else "Done"}</span>' if mark else "")
        form = lambda val, label, primary=False: (
            f'<form method="post" action="/learn/mark"><input type="hidden" name="skill" value="{esc(skill)}">'
            f'<input type="hidden" name="mark" value="{val}"><input type="hidden" name="back" value="{esc(back)}">'
            f'<button class="{"p" if primary else ""}">{label}</button></form>')
        btns = (form("learning", "I'm learning this") if mark != "learning" else form("", "Stop learning"))
        btns += form("done", "Done: I have it now", True) if mark != "done" else form("", "Undo done")
        btns += '<a class="b" style="font-size:12px;padding:3px 8px" href="/skills/pick">I already have it</a>'
        lift = up.get(skill, 0)
        rows.append(
            f'<tr id="learn-{esc(skill.replace(" ", "-").replace("/", "-"))}" class="{mark}"><td><b>{esc(pretty(skill))}</b>{badge}'
            f'<div class="mute" style="font-size:13px"><a href="/?s=new&mode=all&miss={urllib.parse.quote(skill)}">{n} of {total_jobs} jobs</a> ask for it'
            + (f"<br>Would raise Fit a level on <b>{lift}</b> job{'s' if lift != 1 else ''}" if lift else "")
            + f'</div><div class="btns">{btns}</div></td><td>{_res_html(items, tip, skill)}</td></tr>')
    certs = cert_cover(gaps, skip=have)[:6]
    cert_rows = "".join(
        f'<li><a href="{esc(R[k][2])}" target="_blank" rel="noopener"><b>{esc(R[k][1])}</b></a> '
        f'<span class="mute">· {esc(R[k][3])} · {esc(R[k][4])}</span><br><span class="mute" style="font-size:13px">'
        f'Helps with <b>{jobs}</b> of {total_jobs} jobs: covers {esc(", ".join(pretty(s) for s in skills[:8]))}</span></li>'
        for k, jobs, skills in certs)
    return (f'<h2 class="sechead" id="study">Study plan: what to learn for these jobs</h2>'
            f'<p class="mute">The same missing skills as the heat map above, most-asked first, each with free ways to learn it '
            f'and the certification that proves it. <b>Done: I have it now</b> ticks the skill in your skills checklist so it counts '
            f'toward Match and Fit (add it to your resume too). Costs and hours are rough, last looked up {CHECKED}; check the '
            f'provider before paying.</p>'
            + (f'<div class="card"><b>Certifications that cover the most of these jobs</b>'
               f'<p class="mute" style="margin:4px 0">A job counts once if it asks for any skill the certification covers.</p>'
               f'<ol style="margin:0;padding-left:20px">{cert_rows}</ol></div>' if cert_rows else "")
            + f'<div class="card scroll"><table class="study"><thead><tr><th style="width:34%">Skill</th><th>Learn it and prove it</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            + (f'<div class="card"><b>You already have these; they\'re just not on your resume</b>'
               f'<p class="mute" style="margin:4px 0">You ticked them in <a href="/skills/pick">My skills checklist</a>, so no course '
               f'is needed. Adding them to your resume, in the words listings use, raises Fit on these jobs.</p>'
               + ", ".join(f'<a href="/?s=new&mode=all&miss={urllib.parse.quote(s)}">{esc(pretty(s))}</a> ({n} jobs)'
                           for s, n in wording) + "</div>" if wording else "")
            + f'<form method="post" action="/learn/check" style="display:block;margin:8px 0">'
            f'<button>Check links</button> <span class="mute">Visits each course and certification page once to spot broken links (about 30 seconds).</span></form>')
