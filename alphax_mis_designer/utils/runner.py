import frappe
from frappe import _
from frappe.utils import getdate
from alphax_mis_designer.utils.gl_engine import sum_gl


def _month_start(d):
    d = getdate(d)
    return d.replace(day=1)


def _account_list_from_mapping(company: str, rm) -> list[str]:
    accounts = []
    raw_accounts = getattr(rm, 'accounts', None) or ''
    if raw_accounts:
        raw = raw_accounts.replace(',', '\n')
        accounts += [a.strip() for a in raw.splitlines() if a.strip()]

    raw_groups = getattr(rm, 'account_groups', None) or ''
    if raw_groups:
        groups = [g.strip() for g in raw_groups.replace(',', '\n').splitlines() if g.strip()]
        if groups:
            accounts += frappe.get_all('Account', filters={'company': company, 'parent_account': ['in', groups]}, pluck='name') or []

    raw_group = getattr(rm, 'account_group', None) or ''
    if raw_group:
        accounts += frappe.get_all('Account', filters={'company': company, 'parent_account': raw_group}, pluck='name') or []

    seen, out = set(), []
    for a in accounts:
        if a and a not in seen:
            seen.add(a)
            out.append(a)
    return out


def _sql_balance(company: str, date_clause: str, params: dict, accounts: list[str], dim_filters: dict) -> float:
    if not accounts:
        return 0.0
    conditions = [
        'gle.company = %(company)s',
        date_clause,
        'gle.is_cancelled = 0',
        'gle.account in %(accounts)s',
    ]
    sql_params = {'company': company, 'accounts': tuple(accounts), **params}
    for k, v in (dim_filters or {}).items():
        if v:
            conditions.append(f'gle.`{k}` = %({k})s')
            sql_params[k] = v
    q = f"""
        select coalesce(sum(gle.credit),0) - coalesce(sum(gle.debit),0)
        from `tabGL Entry` gle
        where {' and '.join(conditions)}
    """
    return float(frappe.db.sql(q, sql_params)[0][0] or 0.0)


def _value_for_mode(company, from_date, to_date, accounts, dim_filters, balance_mode):
    balance_mode = (balance_mode or 'Period Net').strip()
    month_start = str(_month_start(from_date))
    if balance_mode == 'Opening':
        return _sql_balance(company, 'gle.posting_date < %(from_date)s', {'from_date': from_date}, accounts, dim_filters)
    if balance_mode == 'Closing':
        return _sql_balance(company, 'gle.posting_date <= %(to_date)s', {'to_date': to_date}, accounts, dim_filters)
    if balance_mode in ('YTD', 'MTD'):
        return float(sum_gl(company, month_start, to_date, accounts, dim_filters) or 0.0)
    return float(sum_gl(company, from_date, to_date, accounts, dim_filters) or 0.0)


def _compute_row_values(template, filters):
    company = filters.get('company') or frappe.defaults.get_user_default('Company')
    from_date = filters.get('from_date')
    to_date = filters.get('to_date')
    if not company:
        frappe.throw(_('Company is required'))
    if not from_date or not to_date:
        frappe.throw(_('From Date and To Date are mandatory'))

    rows = list(template.get('row_mappings') or [])
    cols = list(template.get('column_mappings') or [])
    if not cols:
        cols = [frappe._dict({'col_key': 'PERIOD_NET', 'col_label': 'Period Net', 'balance_mode': 'Period Net', 'value_type': 'Amount'})]

    dim_filters = {}
    ignore = {'company', 'from_date', 'to_date', 'mode'}
    for k, v in (filters or {}).items():
        if k in ignore or v in (None, ''):
            continue
        dim_filters[k] = v

    base_values = {}
    row_key_to_label = {}
    for rm in rows:
        row_key = (getattr(rm, 'row_key', None) or getattr(rm, 'label', None) or '').strip() or f'ROW_{len(row_key_to_label)+1}'
        row_key_to_label[row_key] = getattr(rm, 'label', None) or row_key
        row_type = (getattr(rm, 'row_type', None) or 'Account').strip()
        if row_type == 'Heading':
            continue

        for col in cols:
            col_key = (getattr(col, 'col_key', None) or getattr(col, 'col_label', None) or 'COL').strip()
            value_type = (getattr(col, 'value_type', None) or 'Amount').strip()
            balance_mode = getattr(col, 'balance_mode', None) or 'Period Net'

            if row_type in ('Account', 'Account Group'):
                accounts = _account_list_from_mapping(company, rm)
                sign = -1.0 if str(getattr(rm, 'sign', '+1')).strip() == '-1' else float(getattr(rm, 'sign_factor', 1) or 1)
                base_values[(row_key, col_key)] = _value_for_mode(company, from_date, to_date, accounts, dim_filters, balance_mode) * sign
            elif row_type == 'Formula':
                expr = (getattr(rm, 'formula', None) or '').strip()
                ns = {rk: base_values.get((rk, col_key), 0.0) for rk in row_key_to_label.keys()}
                try:
                    base_values[(row_key, col_key)] = float(eval(expr, {'__builtins__': {}}, ns)) if expr else 0.0
                except Exception:
                    base_values[(row_key, col_key)] = 0.0
            elif row_type == 'Total':
                includes = (getattr(rm, 'includes_row_nos', None) or '').strip()
                picks = []
                if includes:
                    for item in includes.replace('\n', ',').split(','):
                        item = item.strip()
                        if item.isdigit():
                            for src in rows:
                                if int(getattr(src, 'row_no', 0) or 0) == int(item):
                                    src_key = (getattr(src, 'row_key', None) or getattr(src, 'label', None) or '').strip()
                                    if src_key:
                                        picks.append(src_key)
                if not picks:
                    picks = [
                        (getattr(src, 'row_key', None) or getattr(src, 'label', None) or '').strip()
                        for src in rows
                        if (getattr(src, 'row_type', None) or '').strip() in ('Account', 'Account Group', 'Formula')
                    ]
                base_values[(row_key, col_key)] = sum(base_values.get((rk, col_key), 0.0) for rk in picks if rk)
            else:
                base_values[(row_key, col_key)] = 0.0

            if value_type == 'Percent':
                compare_key = (getattr(col, 'compare_to_col_key', None) or '').strip()
                denominator = base_values.get((row_key, compare_key), 0.0) if compare_key else 0.0
                numerator = base_values.get((row_key, col_key), 0.0)
                base_values[(row_key, col_key)] = (numerator / denominator * 100.0) if denominator else 0.0
            elif value_type == 'Variance':
                compare_key = (getattr(col, 'compare_to_col_key', None) or '').strip()
                base_values[(row_key, col_key)] = base_values.get((row_key, col_key), 0.0) - base_values.get((row_key, compare_key), 0.0)

    return rows, cols, base_values, row_key_to_label


def run_template(template_name: str, filters: dict, preview_only: bool = True) -> dict:
    tpl = frappe.get_doc('MIS Report Template', template_name)
    company = filters.get('company') or frappe.defaults.get_user_default('Company')
    from_date = filters.get('from_date')
    to_date = filters.get('to_date')
    mode = (filters.get('mode') or 'Actual').strip()

    rows, cols, base_values, row_key_to_label = _compute_row_values(tpl, filters)

    preview_rows = []
    writes = []
    for rm in rows:
        row_key = (getattr(rm, 'row_key', None) or getattr(rm, 'label', None) or '').strip() or 'ROW'
        row_label = getattr(rm, 'label', None) or row_key
        for col in cols:
            col_key = (getattr(col, 'col_key', None) or getattr(col, 'col_label', None) or 'COL').strip()
            col_label = getattr(col, 'col_label', None) or col_key
            val = float(base_values.get((row_key, col_key), 0.0) or 0.0)
            preview_rows.append({
                'row_key': row_key,
                'label': row_label,
                'column_key': col_key,
                'column': col_label,
                'period_label': f'{from_date} → {to_date}',
                'period': f'{from_date} → {to_date}',
                'dimension': col_label,
                'value': val,
                'target_cell': '',
            })
            writes.append({'cell': '', 'value': val})

    return {
        'template': template_name,
        'company': company,
        'from_date': from_date,
        'to_date': to_date,
        'mode': mode,
        'writes': writes,
        'preview': preview_rows[:5000],
        'preview_rows': preview_rows[:5000],
        'row_labels': row_key_to_label,
    }
