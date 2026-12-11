/**
 * Editorial subsets of the released file tasks, independent of the seven output
 * categories. Assign a task by the business operation its recipient requested,
 * once at most. Leave unrelated work unassigned. For example, entering a
 * customer's purchase order belongs to sales, matching receipts to our own
 * orders belongs to procurement, and posting a supplier bill to AP belongs to
 * accounting. Keep the IDs explicit so new tasks require review before inclusion.
 *
 * These are descriptive cuts of published campaigns. Use the same attempts,
 * scorer and cost rules as the full file leaderboard. The separate ERP pilot
 * measures changes to system state and never contributes to these rankings.
 */
export const processGroups = [
  {
    id: "accounting",
    label: "Accounting",
    description: "Agents reconcile payments, process invoices, prepare tax records and close the books.",
    taskIds: [
      "ap-aging", "ar-aging-report", "bank-reconciliation", "bank-statement-pdf",
      "card-expense-coding", "card-statements-pdf", "cash-drawer-variance", "chargeback-tracker",
      "chart-of-accounts-remap", "contractor-1099-list", "credit-notes-apply", "deferred-revenue-schedule",
      "depreciation-schedule", "duplicate-invoice-finder", "duplicate-payments", "expense-categorize",
      "expense-report-audit", "fifo-cogs", "fx-invoice-gains", "gift-card-liability",
      "lockbox-apply", "month-end-accruals", "overdue-reminders", "payments-match", "payments-match-v2",
      "payroll-journal-entry", "payroll-tax-deposits", "petty-cash-reconcile", "plan-change-proration",
      "prepaid-amortization", "property-tax-bills", "quickbooks-customer-import", "receipts-scanned",
      "refund-reconciliation", "sales-tax-by-address", "sales-tax-liability", "shared-cost-allocation",
      "stripe-customer-import", "superbill-codes", "supplier-invoices-to-csv", "tenant-ledger-balances",
      "tenant-statements", "tuition-collections", "vendor-1099-totals", "vendor-statement-reconcile",
      "vendor-tax-forms", "venue-invoices", "woocommerce-orders-to-journal", "xero-sales-invoices-import",
      "ynab-transactions-import",
    ],
  },
  {
    id: "procurement",
    label: "Procurement",
    description: "Agents compare quotes, review supplier terms, track purchase orders and analyze spending.",
    taskIds: [
      "catering-quotes-table", "contract-key-terms", "contract-renewal-summary", "insurance-certificates",
      "open-purchase-orders", "packing-slips-vs-po", "price-list-update", "procurement-savings",
      "quote-comparison", "rfq-email", "supplier-catalog-imperial", "supplier-dispute-letter",
      "vendor-contact-merge", "vendor-price-sheets", "vendor-spend-categories",
    ],
  },
  {
    id: "inventory",
    label: "Inventory",
    description: "Agents reconcile counts, value stock, prepare reorders and migrate inventory records.",
    taskIds: [
      "amazon-inventory-loader", "inventory-count-reconcile", "inventory-shrinkage",
      "inventory-tracker-page", "inventory-valuation", "reorder-list", "sku-crosswalk-migration",
      "square-inventory-import", "variants-flatten",
    ],
  },
  {
    id: "manufacturing",
    label: "Manufacturing",
    description: "Agents calculate material costs from a bill of materials and report yield and scrap by production line.",
    taskIds: ["bom-cost-rollup", "production-yield"],
  },
  {
    id: "sales",
    label: "Sales",
    description: "Agents maintain CRM records, prepare proposals, enter customer orders and report sales performance.",
    taskIds: [
      "business-cards-scanned", "campaign-cpl-report", "commission-calculation", "commission-clawbacks",
      "customer-dedupe", "customer-value-summary", "hubspot-deals-import", "lead-source-rollup",
      "menu-item-performance", "monthly-report", "monthly-report-v9", "multi-currency-sales",
      "notes-to-activities", "price-increase-notice", "price-list-page", "promo-code-analysis",
      "proposal-from-notes", "purchase-orders-pdf", "quarterly-sales-report", "regional-sales-monthly",
      "retention-cohorts", "returns-analysis", "sales-pivot-by-rep", "salesforce-lead-import",
      "subscription-status-monthly", "wide-to-long-sales",
    ],
  },
  {
    id: "hr",
    label: "HR",
    description: "Agents support hiring and onboarding, maintain staff records, check shift coverage and prepare payroll.",
    taskIds: [
      "clock-punch-audit", "cv-batch-extraction", "gusto-employee-import", "job-posting-from-notes",
      "mileage-reimbursement", "onboarding-welcome-email", "pay-stubs-extraction", "payroll-quarterly-summary",
      "policy-update-memo", "schedule-change-notices", "shift-coverage-gaps", "staff-directory-merge",
      "staff-utilization", "team-directory-page", "timesheet-consolidate", "timesheets-scanned", "tip-pooling",
    ],
  },
  {
    id: "finance",
    label: "Finance",
    description: "Agents track budgets, analyze cash flow and margins, and prepare reports for lenders and investors.",
    taskIds: [
      "budget-vs-actual", "cash-flow-monthly", "dept-expense-report", "fleet-cost-per-mile",
      "grant-budget-tracking", "investor-update", "lease-abstracts", "loan-schedule-check",
      "menu-cost-sheet", "mrr-report", "project-budget-burn", "project-margin", "rent-roll-build",
    ],
  },
];

export function processGroup(id: string) {
  return processGroups.find(group => group.id === id);
}
