const BASE = "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

// ── Types ────────────────────────────────────────────────────────────────────

export interface Account {
  id: number;
  name: string;
  account_type: string;
  last_imported: string | null;
}

export interface Transaction {
  id: number;
  statement_id: number;
  account_id: number;
  account_name: string | null;
  date: string;
  raw_description: string;
  display_name: string;
  amount: number;
  category: string;
  category_override: boolean;
  original_institution_category: string | null;
  transaction_type: string;
  notes: string | null;
  is_excluded: boolean;
  created_at: string;
}

export interface TransactionPage {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface AccountSummary {
  name: string;
  transaction_count: number;
  total: number;
}

export interface MonthlySummary {
  total_spent: number;
  total_income: number;
  net: number;
  by_category: Record<string, number>;
  big_box_total: number;
  starting_balance: number | null;
  ending_balance: number | null;
  accounts: AccountSummary[];
  missing_accounts: string[];
}

export interface TrendPoint {
  month: number;
  year: number;
  label: string;
  total_spent: number;
  total_income: number;
  net: number;
  ending_balance: number | null;
}

export interface UploadResult {
  imported: number;
  skipped_duplicates: number;
  account: string;
  month: number;
  year: number;
}

export interface CategoryRule {
  id: number;
  merchant_pattern: string;
  category: string;
  created_at: string;
}

// ── API calls ────────────────────────────────────────────────────────────────

export async function uploadFiles(files: FileList | File[]): Promise<UploadResult[]> {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  const res = await fetch(`${BASE}/upload`, { method: "POST", body: form });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Upload failed: ${res.status}`);
  }
  return res.json();
}

export async function getTransactions(params: {
  month?: number;
  year?: number;
  account_id?: number;
  category?: string;
  search?: string;
  show_excluded?: boolean;
  page?: number;
  page_size?: number;
}): Promise<TransactionPage> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  return request(`/transactions?${qs}`);
}

export async function updateTransaction(
  id: number,
  data: { category?: string; display_name?: string; notes?: string; is_excluded?: boolean }
): Promise<Transaction> {
  return request(`/transactions/${id}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

export async function getSummary(month: number, year: number): Promise<MonthlySummary> {
  return request(`/summary?month=${month}&year=${year}`);
}

export async function getTrend(months = 6): Promise<TrendPoint[]> {
  return request(`/trend?months=${months}`);
}

export async function getAccounts(): Promise<Account[]> {
  return request("/accounts");
}

export async function getCategories(): Promise<string[]> {
  return request("/categories");
}

export async function getCategoryRules(): Promise<CategoryRule[]> {
  return request("/settings/category-rules");
}

export async function deleteCategoryRule(id: number): Promise<void> {
  await request(`/settings/category-rules/${id}`, { method: "DELETE" });
}

export async function exportToCsv(
  month: number,
  year: number,
): Promise<Blob> {
  const res = await fetch(`${BASE}/export/csv`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ month, year }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Export failed: ${res.status}`);
  }
  return res.blob();
}

export async function updateStatementBalances(
  stmtId: number,
  data: { starting_balance?: number; ending_balance?: number }
) {
  return request(`/statements/${stmtId}/balances`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}
