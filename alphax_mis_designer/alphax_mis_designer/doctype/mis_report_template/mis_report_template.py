import json
import re
import frappe
from frappe.model.document import Document
from frappe import _
from openpyxl import load_workbook
from alphax_mis_designer.utils.xlsx_importer import import_xlsx
from alphax_mis_designer.utils.mapping_suggester import suggest_row_mappings
from alphax_mis_designer.utils.account_matcher import match_accounts, match_account_groups
from alphax_mis_designer.utils.runner import run_template


def _json_safe(obj):
    rgb = getattr(obj, "rgb", None)
    if rgb:
        return str(rgb)
    for attr in ("indexed", "theme", "tint", "type"):
        val = getattr(obj, attr, None)
        if val is not None:
            try:
                return int(val)
            except Exception:
                return str(val)
    try:
        return str(obj)
    except Exception:
        return None


def _resolve_file_path(file_url: str | None) -> str:
    if not file_url:
        frappe.throw(_("Attach a Template XLSX first."))
    file_doc = frappe.get_doc("File", {"file_url": file_url})
    path = file_doc.get_full_path() if file_doc else None
    if not path:
        frappe.throw(_("Cannot resolve XLSX file path."))
    return path


def _slug(value: str, fallback: str = "ROW") -> str:
    value = re.sub(r"[^A-Z0-9]+", "_", (value or "").upper()).strip("_")
    return (value or fallback)[:140]


class MISReportTemplate(Document):

    def validate(self):
        self._normalize_row_keys()

    def _normalize_row_keys(self):
        seen = set()
        for idx, row in enumerate(self.get("row_mappings") or [], start=1):
            label = (getattr(row, "label", None) or getattr(row, "row_key", None) or f"ROW_{idx}").strip()
            row_key = _slug(label, f"ROW_{idx}")
            base = row_key
            seq = 2
            while row_key in seen:
                suffix = f"_{seq}"
                row_key = (base[: max(1, 140 - len(suffix))] + suffix).strip("_")
                seq += 1
            row.row_key = row_key
            if hasattr(row, "row_no") and not getattr(row, "row_no", None):
                row.row_no = idx
            seen.add(row_key)

    @frappe.whitelist()
    def diagnose_template(self):
        findings = {
            "template": self.name,
            "template_xlsx": self.template_xlsx,
            "map_sheet_name": (getattr(self, "map_sheet_name", None) or "MAP").strip() or "MAP",
            "row_mapping_count": len(self.get("row_mappings") or []),
            "column_mapping_count": len(self.get("column_mappings") or []),
            "has_layout_json": 1 if self.layout_json else 0,
            "sample_row_keys": [getattr(r, "row_key", None) for r in (self.get("row_mappings") or [])[:10]],
            "issues": [],
            "recommendations": [],
        }
        if self.template_xlsx:
            path = _resolve_file_path(self.template_xlsx)
            wb = load_workbook(path, data_only=True)
            findings["sheet_names"] = wb.sheetnames
            if findings["map_sheet_name"] not in wb.sheetnames:
                findings["issues"].append(_("MAP sheet '{0}' was not found in the workbook.").format(findings["map_sheet_name"]))
                findings["recommendations"].append(_("Rename the worksheet to MAP or update the MAP Sheet Name field."))
        else:
            findings["sheet_names"] = []
            findings["issues"].append(_("No template XLSX attached."))
        if not findings["has_layout_json"]:
            findings["issues"].append(_("Layout JSON is empty. Run 'Import From Excel'."))
        if not findings["row_mapping_count"]:
            findings["issues"].append(_("No row mappings found. Run 'Quick Setup', 'Import MAP Sheet', or maintain mappings manually."))
        if not findings["column_mapping_count"]:
            findings["issues"].append(_("No column mappings found. Run 'Build Default Columns'."))
        duplicate_keys = []
        seen = set()
        for r in self.get("row_mappings") or []:
            rk = (getattr(r, "row_key", None) or "").strip().upper()
            if not rk:
                continue
            if rk in seen:
                duplicate_keys.append(rk)
            seen.add(rk)
        if duplicate_keys:
            findings["issues"].append(_("Duplicate row keys detected: {0}").format(", ".join(sorted(set(duplicate_keys))[:20])))
        findings["status"] = "warning" if findings["issues"] else "ok"
        return findings

    @frappe.whitelist()
    def import_from_excel(self):
        path = _resolve_file_path(self.template_xlsx)
        layout = import_xlsx(path)
        self.layout_json = json.dumps(layout, ensure_ascii=False, default=_json_safe)
        self.import_log = ((self.import_log or "") + "\n" + _("Imported {0} sheet(s). Layout refreshed.").format(len(layout.get("sheets", [])))).strip()
        self.save(ignore_permissions=True)
        return {"ok": True, "sheets": [s.get("title") for s in layout.get("sheets", [])]}

    @frappe.whitelist()
    def build_default_columns(self, mode: str = "management"):
        mode = (mode or "management").strip().lower()
        presets = {
            "standard": [
                {"col_key": "OPENING", "col_label": "Opening", "balance_mode": "Opening", "value_type": "Amount"},
                {"col_key": "PERIOD_NET", "col_label": "Period Net", "balance_mode": "Period Net", "value_type": "Amount"},
                {"col_key": "CLOSING", "col_label": "Closing", "balance_mode": "Closing", "value_type": "Amount"},
            ],
            "management": [
                {"col_key": "MTD", "col_label": "MTD", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "YTD", "col_label": "YTD", "balance_mode": "YTD", "value_type": "Amount"},
                {"col_key": "CLOSING", "col_label": "Closing", "balance_mode": "Closing", "value_type": "Amount"},
            ],
            "variance": [
                {"col_key": "MTD", "col_label": "MTD", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "YTD", "col_label": "YTD", "balance_mode": "YTD", "value_type": "Amount"},
                {"col_key": "YTD_PCT", "col_label": "YTD % of MTD", "balance_mode": "YTD", "value_type": "Percent", "compare_to_col_key": "MTD"},
            ],
            "extended": [
                {"col_key": "OPENING", "col_label": "Opening", "balance_mode": "Opening", "value_type": "Amount"},
                {"col_key": "MTD", "col_label": "MTD", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "YTD", "col_label": "YTD", "balance_mode": "YTD", "value_type": "Amount"},
                {"col_key": "CLOSING", "col_label": "Closing", "balance_mode": "Closing", "value_type": "Amount"},
            ],
            "board_pack": [
                {"col_key": "MTD", "col_label": "Current Month", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "PRIOR_MTD", "col_label": "Prior Month", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "YTD", "col_label": "YTD", "balance_mode": "YTD", "value_type": "Amount"},
                {"col_key": "CLOSING", "col_label": "Closing", "balance_mode": "Closing", "value_type": "Amount"},
            ],
            "budget_variance": [
                {"col_key": "ACTUAL", "col_label": "Actual", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "BUDGET", "col_label": "Budget", "balance_mode": "MTD", "value_type": "Amount"},
                {"col_key": "VAR", "col_label": "Variance", "balance_mode": "MTD", "value_type": "Amount", "compare_to_col_key": "BUDGET"},
                {"col_key": "VAR_PCT", "col_label": "Variance %", "balance_mode": "MTD", "value_type": "Percent", "compare_to_col_key": "BUDGET"},
            ],
        }
        self.set("column_mappings", [])
        for row in presets.get(mode, presets["management"]):
            self.append("column_mappings", row)
        self.save(ignore_permissions=True)
        return {"ok": True, "mode": mode, "columns_created": len(self.get("column_mappings") or [])}

    @frappe.whitelist()
    def suggest_row_mappings(self, sheet_name: str | None = None, max_rows: int = 250, overwrite: int = 0,
                            header_row: int | None = None, first_month_col: str | None = None,
                            period_col_step: int | None = None, label_col: int | None = None):
        path = _resolve_file_path(self.template_xlsx)
        data = suggest_row_mappings(
            path,
            sheet_name=sheet_name,
            max_rows=int(max_rows or 250),
            header_row=int(header_row) if header_row else None,
            first_month_col=first_month_col,
            period_col_step=int(period_col_step) if period_col_step else None,
            label_col=int(label_col) if label_col else None,
        )
        if data.get("error"):
            return data

        if int(overwrite or 0):
            self.set("row_mappings", [])

        existing_keys = set((getattr(x, "row_key", None) or "").strip().upper() for x in (self.row_mappings or []))
        added = 0
        for s in data.get("suggestions", []):
            row_key = _slug(s.get("row_key") or s.get("label") or "ROW")
            if row_key in existing_keys:
                continue
            self.append("row_mappings", {
                "row_no": len(self.get("row_mappings") or []) + 1,
                "row_type": "Account",
                "row_key": row_key,
                "label": s.get("label"),
            })
            added += 1
            existing_keys.add(row_key)

        self.import_log = ((self.import_log or "") + "\n" + _("Suggested {0} row mappings (added {1}).").format(len(data.get("suggestions", [])), added)).strip()
        self.save(ignore_permissions=True)
        data["added"] = added
        return data

    @frappe.whitelist()
    def auto_match_accounts(self, company: str, overwrite: int = 0, limit: int = 5):
        if not company:
            frappe.throw(_("Company is required"))
        overwrite = int(overwrite or 0)
        limit = int(limit or 5)
        updated = 0
        preview = []
        for rm in (self.row_mappings or []):
            label = (getattr(rm, "label", None) or "").strip()
            if not label:
                continue
            if (getattr(rm, "accounts", None) or getattr(rm, "account_group", None)) and not overwrite:
                continue
            accs = match_accounts(company, label, limit=limit)
            grps = match_account_groups(company, label, limit=limit)
            if hasattr(rm, "accounts") and accs:
                rm.accounts = "\n".join(accs)
            if hasattr(rm, "account_group") and grps and not accs:
                rm.account_group = grps[0]
            if accs or grps:
                updated += 1
            preview.append({"row_key": rm.row_key, "label": label, "accounts": accs, "account_groups": grps})
        self.import_log = ((self.import_log or "") + "\n" + _("Auto-matched accounts for {0} row(s). ").format(updated)).strip()
        self.save(ignore_permissions=True)
        return {"updated": updated, "preview": preview[:200]}

    @frappe.whitelist()
    def import_map_sheet(self, overwrite: int = 0):
        path = _resolve_file_path(self.template_xlsx)
        sheet_name = (getattr(self, 'map_sheet_name', None) or 'MAP').strip() or 'MAP'
        wb = load_workbook(path, data_only=True)
        if sheet_name not in wb.sheetnames:
            frappe.throw(_("MAP sheet not found: {0}").format(sheet_name))
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            frappe.throw(_("MAP sheet is empty"))

        header_idx = None
        header = []
        for idx, row in enumerate(rows[:15], start=1):
            norm = [str(x).strip().lower() if x is not None else '' for x in row]
            joined = ' | '.join(norm)
            if 'classification' in joined or 'p&l' in joined or 'account' in joined or 'label' in joined:
                header_idx = idx
                header = norm
                break
        if header_idx is None:
            for idx, row in enumerate(rows, start=1):
                norm = [str(x).strip().lower() if x is not None else '' for x in row]
                if any(norm):
                    header_idx = idx
                    header = norm
                    break

        def _find_col(cands):
            for i, h in enumerate(header):
                for c in cands:
                    if c in h:
                        return i
            return None

        acc_idx = _find_col(['account', 'gl', 'ledger'])
        label_idx = _find_col(['classification', 'p&l', 'label', 'group', 'report row'])
        if acc_idx is None or label_idx is None:
            non_empty = [i for i, h in enumerate(header) if h]
            if len(non_empty) >= 2:
                acc_idx = non_empty[0]
                label_idx = non_empty[-1]
            else:
                frappe.throw(_("Could not identify Account and Label columns in MAP sheet"))

        mapping = {}
        duplicates = 0
        raw_rows = 0
        for row in rows[header_idx:]:
            vals = list(row)
            acc = vals[acc_idx] if acc_idx < len(vals) else None
            lbl = vals[label_idx] if label_idx < len(vals) else None
            acc = str(acc).strip() if acc is not None else ''
            lbl = str(lbl).strip() if lbl is not None else ''
            if not acc or not lbl:
                continue
            if acc.lower() in ('account', 'account name', 'gl account') or 'classification' in lbl.lower():
                continue
            raw_rows += 1
            current = mapping.setdefault(lbl, [])
            if acc in current:
                duplicates += 1
            else:
                current.append(acc)

        if int(overwrite or 0):
            self.set('row_mappings', [])

        existing_keys = set((getattr(rm, 'row_key', None) or '').strip().upper() for rm in (self.row_mappings or []))
        added = 0
        skipped = 0
        for label, accounts in mapping.items():
            row_key = _slug(label)
            if row_key in existing_keys:
                skipped += 1
                continue
            self.append('row_mappings', {
                'row_no': len(self.get('row_mappings') or []) + 1,
                'row_type': 'Account',
                'row_key': row_key,
                'label': label,
                'accounts': '\\n'.join(accounts),
                'sign': '+1'
            })
            added += 1
            existing_keys.add(row_key)

        self.import_log = ((self.import_log or '') + "\n" + _("Imported MAP sheet '{0}'. Source rows: {1}; added {2}; skipped {3}; ignored {4} duplicate account rows.").format(sheet_name, raw_rows, added, skipped, duplicates)).strip()
        self.save(ignore_permissions=True)
        return {'ok': True, 'rows_created': added, 'rows_skipped': skipped, 'duplicate_accounts_ignored': duplicates, 'labels': list(mapping.keys())[:50]}

    @frappe.whitelist()
    def mapping_summary(self):
        rows = list(self.get('row_mappings') or [])
        total = len(rows)
        typed = {}
        without_accounts = []
        for r in rows:
            rt = (getattr(r, 'row_type', None) or 'Unknown').strip() or 'Unknown'
            typed[rt] = typed.get(rt, 0) + 1
            if rt in ('Account', 'Account Group') and not ((getattr(r, 'accounts', None) or '').strip() or (getattr(r, 'account_group', None) or '').strip()):
                without_accounts.append(getattr(r, 'label', None) or getattr(r, 'row_key', None) or 'Unnamed')
        return {
            'template': self.name,
            'total_rows': total,
            'by_type': typed,
            'rows_without_accounts': without_accounts[:50],
            'column_count': len(self.get('column_mappings') or []),
            'has_layout_json': 1 if self.layout_json else 0,
        }

    @frappe.whitelist()
    def quick_setup(self, company: str | None = None, column_mode: str = 'management', overwrite: int = 0):
        actions = []
        if self.template_xlsx and not self.layout_json:
            self.import_from_excel()
            actions.append('import_from_excel')
        self.build_default_columns(column_mode)
        actions.append(f'build_default_columns:{column_mode}')
        if self.template_xlsx:
            try:
                self.import_map_sheet(overwrite=overwrite)
                actions.append('import_map_sheet')
            except Exception as exc:
                actions.append(f'import_map_sheet_failed:{exc}')
        if company:
            try:
                self.auto_match_accounts(company=company, overwrite=0, limit=5)
                actions.append(f'auto_match_accounts:{company}')
            except Exception as exc:
                actions.append(f'auto_match_accounts_failed:{exc}')
        return {
            'ok': True,
            'actions': actions,
            'diagnostics': self.diagnose_template(),
            'summary': self.mapping_summary(),
        }

    @frappe.whitelist()
    def seed_financial_rows(self, statement_type: str = 'pnl', overwrite: int = 0):
        statement_type = (statement_type or 'pnl').strip().lower()
        presets = {
            'pnl': [
                ('REVENUE', 'Revenue'),
                ('COST_OF_SALES', 'Cost of Sales'),
                ('GROSS_PROFIT', 'Gross Profit'),
                ('OPERATING_EXPENSES', 'Operating Expenses'),
                ('EBITDA', 'EBITDA'),
                ('DEPRECIATION', 'Depreciation'),
                ('OPERATING_PROFIT', 'Operating Profit'),
                ('FINANCE_COST', 'Finance Cost'),
                ('NET_PROFIT', 'Net Profit'),
            ],
            'balance_sheet': [
                ('CURRENT_ASSETS', 'Current Assets'),
                ('NON_CURRENT_ASSETS', 'Non Current Assets'),
                ('TOTAL_ASSETS', 'Total Assets'),
                ('CURRENT_LIABILITIES', 'Current Liabilities'),
                ('NON_CURRENT_LIABILITIES', 'Non Current Liabilities'),
                ('TOTAL_LIABILITIES', 'Total Liabilities'),
                ('EQUITY', 'Equity'),
                ('TOTAL_LIABILITIES_AND_EQUITY', 'Total Liabilities and Equity'),
            ],
            'cashflow': [
                ('OPERATING_CASHFLOW', 'Operating Cash Flow'),
                ('INVESTING_CASHFLOW', 'Investing Cash Flow'),
                ('FINANCING_CASHFLOW', 'Financing Cash Flow'),
                ('NET_CASH_MOVEMENT', 'Net Cash Movement'),
                ('OPENING_CASH', 'Opening Cash'),
                ('CLOSING_CASH', 'Closing Cash'),
            ],
        }
        rows = presets.get(statement_type, presets['pnl'])
        if int(overwrite or 0):
            self.set('row_mappings', [])
        existing = {(getattr(r, 'row_key', None) or '').strip().upper() for r in (self.row_mappings or [])}
        added = 0
        for row_key, label in rows:
            if row_key in existing:
                continue
            self.append('row_mappings', {
                'row_key': row_key,
                'label': label,
            })
            existing.add(row_key)
            added += 1
        self.import_log = ((self.import_log or '') + "\n" + _("Seeded {0} preset row(s) for {1}.").format(added, statement_type)).strip()
        self.save(ignore_permissions=True)
        return {'ok': True, 'statement_type': statement_type, 'rows_added': added, 'total_rows': len(self.get('row_mappings') or [])}

    @frappe.whitelist()
    def executive_summary(self):
        diag = self.diagnose_template()
        summary = self.mapping_summary()
        score = 100
        penalties = [
            (0 if self.template_xlsx else 20),
            (0 if summary.get('has_layout_json') else 20),
            (0 if summary.get('total_rows') else 20),
            (0 if summary.get('column_count') else 15),
            min(len(summary.get('rows_without_accounts') or []) * 2, 25),
        ]
        score = max(0, score - sum(penalties))
        stage = 'Production Ready' if score >= 85 else 'Needs Minor Setup' if score >= 65 else 'Needs Configuration'
        recommendations = list(diag.get('recommendations') or [])
        if not summary.get('total_rows'):
            recommendations.append(_('Use Seed Financial Rows to create a starter P&L or Balance Sheet structure.'))
        if summary.get('total_rows') and summary.get('rows_without_accounts'):
            recommendations.append(_('Run Auto Match Accounts or map accounts manually before publishing the report.'))
        if summary.get('column_count', 0) < 3:
            recommendations.append(_('Use Build Default Columns with Board Pack or Budget Variance preset for management reporting.'))
        use_cases = []
        if summary.get('total_rows'):
            use_cases.append('CFO Pack')
        if summary.get('column_count') >= 3:
            use_cases.append('Monthly MIS')
        if summary.get('has_layout_json'):
            use_cases.append('Excel Replica Preview')
        return {
            'template': self.name,
            'readiness_score': score,
            'stage': stage,
            'diagnostics': diag,
            'summary': summary,
            'recommended_use_cases': use_cases,
            'recommendations': recommendations[:12],
        }

    @frappe.whitelist()
    def render_html(self, company: str, from_date: str, to_date: str, mode: str = 'Actual', **kwargs):
        filters = {'company': company, 'from_date': from_date, 'to_date': to_date, 'mode': mode}
        filters.update(kwargs or {})
        result = run_template(self.name, filters, preview_only=True)
        preview_rows = result.get('preview_rows', []) or result.get('preview', [])
        if not preview_rows:
            return {'html': '<div class="text-muted">No preview rows generated.</div>'}
        cols = ['row_key', 'label', 'column', 'period_label', 'value']
        html = ['<div class="alphax-mis-preview"><style>.alphax-mis-preview{font-family:Inter,Arial,sans-serif;padding:14px}.alphax-mis-preview .meta{margin:0 0 12px;color:#666;font-size:12px}.alphax-mis-preview table{border-collapse:collapse;width:100%;font-size:12px}.alphax-mis-preview th,.alphax-mis-preview td{border:1px solid #ddd;padding:6px}.alphax-mis-preview th{background:#fafafa}.alphax-mis-preview td.num{text-align:right}</style>']
        html.append(f'<div class="meta"><strong>{frappe.utils.escape_html(self.name)}</strong> | {frappe.utils.escape_html(company)} | {frappe.utils.escape_html(from_date)} → {frappe.utils.escape_html(to_date)} | Mode: {frappe.utils.escape_html(mode)}</div>')
        html.append('<table><thead><tr>')
        html += [f'<th>{c}</th>' for c in cols]
        html += ['</tr></thead><tbody>']
        for r in preview_rows[:1000]:
            html.append('<tr>')
            for c in cols:
                v = r.get(c, '')
                if c == 'period_label' and not v:
                    v = r.get('period', '')
                if c == 'column' and not v:
                    v = r.get('dimension', '')
                cls = ' class="num"' if c == 'value' else ''
                html.append(f'<td{cls}>{frappe.utils.escape_html(str(v))}</td>')
            html.append('</tr>')
        html.append('</tbody></table></div>')
        return {'html': ''.join(html), 'preview_rows': preview_rows[:1000]}
