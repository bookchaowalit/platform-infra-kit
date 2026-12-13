---
title: ERP and Enterprise Systems Lab Plan
status: durable
tags: [durable, operations, plan, portfolio]
updated: 2026-12-13
---

# ERP and Enterprise Systems Lab Plan

Goal: learn the enterprise systems that consulting clients use and build a
portfolio of demo cases. Lab only: demo data, no customer data, no company
(nexatech) data or accounts.

## What runs where

| System | Where | Status |
|---|---|---|
| Odoo 19 | VM 202 `vivobook-s14-erp-lab` (asus-pve), Docker, `:8069`, database `demo` | installed; VM off when not in use (`qm start 202`) |
| ERPNext v16 | — | tried on VM 202, deleted 2026-12-08; the owner tries ERPNext at work |
| Dynamics 365 Business Central | Microsoft cloud trial | trial since 2026-12-13 |
| SAP | SAP S/4HANA Cloud Public Edition trial (shared tenant, sample data, guided tours, no customizing); BTP or ABAP Platform Trial only for extension/developer work | trial since 2026-12-13 |
| ServiceNow | Personal Developer Instance (cloud, free) | idea |
| Salesforce | Developer Edition (cloud, free) | idea |

Vendor systems stay on the vendor's free cloud offers: no homelab capacity is
needed for them. Check each offer's current terms before signing up.

## Dynamics 365 Business Central trial (owner does the sign-up)

1. Make a lab address on the own domain, e.g. `d365lab@bookchaowalit.com`
   (iCloud Mail custom domain). Gmail/Outlook.com are refused; the nexatech
   address must not be used.
2. Dynamics 365 trial page → Finance and operations → Business Central
   "Try for free"; sign up with the lab address.
3. Side effect: Microsoft makes an unmanaged Entra tenant for
   `bookchaowalit.com`. Using the domain with a paid Microsoft 365 tenant later
   needs an "admin takeover".
4. Start with the CRONUS sample company; Thailand localization if offered.

Demo cases: quote to cash; procure to pay with stock; month-end close and a
Power BI report; an integration through the Business Central API or Power
Automate; the same process in Odoo, written up as a comparison.

## Self-hosted additions (open source, Docker on VM 202)

**Decision 2026-12-08:** the lab runs Odoo only for now. The list below is
kept as options for later; nothing in it is deployed.

The homelab already has K3s, Argo CD, NetBox, Grafana/Prometheus/Loki and a
private registry, so these add only what an enterprise consultant shows that
is missing. RAM figures are rough estimates; VM 202 has 6 GiB (balloon down to
3 GiB) plus 4 GiB swap, Odoo uses about 1 GiB, so add at most two or three at a
time and stop what is not in use.

| Priority | System | Plays the role of | Why it helps a consultant | Rough RAM |
|---|---|---|---|---|
| 1 | Keycloak | Entra ID / Okta (SSO) | Single sign-on into Odoo and the other apps: every ERP project has an identity piece | ~0.7 GiB |
| 1 | n8n | iPaaS (Power Automate, Boomi, SAP Integration Suite) | Integration flows between ERP, CRM and others: the skill the market lacks most | ~0.3 GiB |
| 1 | Metabase | Power BI / SAP Analytics | Dashboards on top of the Odoo database: management reporting for demos | ~1 GiB |
| 2 | GLPI | ServiceNow ITSM / ITAM | Incident, request and asset processes (ITIL) | ~0.3 GiB |
| 2 | Twenty CRM | Salesforce / Dynamics 365 Sales | CRM linked to the ERP through n8n | ~1 GiB |
| 3 | Camunda 8 or Flowable | SAP Build Process Automation / Pega | BPMN process modelling and approvals | 2+ GiB (Camunda heavy) |
| 3 | Paperless-ngx | Document management | Scan invoices, OCR, feed the ERP | ~0.5 GiB |

Portfolio story that ties them together: one fictitious Thai SME, with sign-in
through Keycloak, sales in Twenty CRM, orders and stock and accounts in Odoo,
n8n moving data between them, Metabase for the owner's dashboard, and GLPI for
its IT support. The same processes are then shown in Business Central and SAP
trials.

If VM 202 runs short of memory, the options are: stop idle stacks; raise VM 202
after VM 201 shrinks; or move the light tools to the K3s cluster on beelink.

## Open items

- [x] Owner: signed up for the Business Central trial (2026-12-13; 30 days, extend once by about 2027-01-12 with Extend Trial).
- [x] Owner: signed up for the SAP S/4HANA Cloud Public Edition trial (2026-12-13; 30 days per the trial page). It replaces the BTP trial for ERP processes: BTP is a developer platform without sales or purchasing.
- [ ] Optional: Tailscale on VM 202 (owner runs the install and `tailscale up`).
- [ ] Later, if wanted: pick self-hosted additions from the list above (not now).
- [x] ERPNext deleted from VM 202 (2026-12-08).
- [x] VM 202 added to the asus-pve host manual (`operations/agents/hosts/asus-pve/AGENTS.md`).
