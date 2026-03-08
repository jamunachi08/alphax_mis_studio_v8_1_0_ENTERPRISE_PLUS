frappe.ui.form.on('MIS Report Template', {
  refresh(frm) {
    if (frm.is_new()) return;

    frm.add_custom_button(__('Quick Setup'), async () => {
      const d = new frappe.ui.Dialog({
        title: __('Quick Setup MIS Template'),
        fields: [
          {fieldname:'company', fieldtype:'Link', options:'Company', label:'Company'},
          {fieldname:'column_mode', fieldtype:'Select', label:'Column Mode', options:`management
standard
extended
variance
board_pack
budget_variance`, default:'management'},
          {fieldname:'overwrite', fieldtype:'Check', label:'Overwrite Existing Row Mappings', default:0},
        ],
        primary_action_label: __('Run Setup'),
        primary_action: async (vals) => {
          const r = await frm.call('quick_setup', vals);
          const m = r.message || {};
          frappe.msgprint({
            title: __('Quick Setup Completed'),
            message: __('Actions: {0}<br>Rows: {1}<br>Columns: {2}', [
              (m.actions || []).join(', '),
              (m.summary && m.summary.total_rows) || 0,
              (m.summary && m.summary.column_count) || 0,
            ]),
            indicator: 'green'
          });
          frm.reload_doc();
          d.hide();
        }
      });
      d.show();
    }, __('Actions'));

    frm.add_custom_button(__('Import From Excel'), async () => {
      await frm.call('import_from_excel');
      frappe.msgprint(__('Layout imported successfully.'));
      frm.reload_doc();
    }, __('Actions'));

    frm.add_custom_button(__('Import MAP Sheet'), async () => {
      const d = new frappe.ui.Dialog({
        title: __('Import MAP Sheet'),
        fields: [
          {fieldname:'overwrite', fieldtype:'Check', label:'Overwrite Existing Row Mappings', default:0}
        ],
        primary_action_label: __('Import'),
        primary_action: async (vals) => {
          const r = await frm.call('import_map_sheet', vals);
          const m = r.message || {};
          frappe.msgprint(__('MAP imported. Added: {0}, Skipped: {1}, Duplicates ignored: {2}', [m.rows_created || 0, m.rows_skipped || 0, m.duplicate_accounts_ignored || 0]));
          frm.reload_doc();
          d.hide();
        }
      });
      d.show();
    }, __('Actions'));

    frm.add_custom_button(__('Build Default Columns'), async () => {
      const d = new frappe.ui.Dialog({
        title: __('Build Default Columns'),
        fields: [
          {fieldname:'mode', fieldtype:'Select', options:`management
standard
extended
variance
board_pack
budget_variance`, label:'Preset Mode', default:'management'}
        ],
        primary_action_label: __('Build'),
        primary_action: async (vals) => {
          const r = await frm.call('build_default_columns', vals);
          const m = r.message || {};
          frappe.msgprint(__('Columns created: {0}', [m.columns_created || 0]));
          frm.reload_doc();
          d.hide();
        }
      });
      d.show();
    }, __('Actions'));

    frm.add_custom_button(__('Seed Financial Rows'), async () => {
      const d = new frappe.ui.Dialog({
        title: __('Seed Financial Rows'),
        fields: [
          {fieldname:'statement_type', fieldtype:'Select', options:`pnl
balance_sheet
cashflow`, label:'Statement Type', default:'pnl'},
          {fieldname:'overwrite', fieldtype:'Check', label:'Overwrite Existing Row Mappings', default:0}
        ],
        primary_action_label: __('Seed'),
        primary_action: async (vals) => {
          const r = await frm.call('seed_financial_rows', vals);
          const m = r.message || {};
          frappe.msgprint(__('Rows added: {0}. Total rows: {1}', [m.rows_added || 0, m.total_rows || 0]));
          frm.reload_doc();
          d.hide();
        }
      });
      d.show();
    }, __('Actions'));

    frm.add_custom_button(__('Executive Summary'), async () => {
      const r = await frm.call('executive_summary');
      const m = r.message || {};
      const recs = (m.recommendations || []).map(x => `<li>${frappe.utils.escape_html(x)}</li>`).join('');
      const uses = (m.recommended_use_cases || []).map(x => `<span class="badge badge-primary" style="margin-right:6px">${frappe.utils.escape_html(x)}</span>`).join('');
      frappe.msgprint({
        title: __('Executive Summary'),
        message: `
          <p><strong>Readiness Score:</strong> ${m.readiness_score || 0}/100</p>
          <p><strong>Stage:</strong> ${frappe.utils.escape_html(m.stage || '')}</p>
          <p><strong>Suggested Use Cases:</strong><br>${uses || 'None yet'}</p>
          <p><strong>Recommendations</strong></p>
          <ul>${recs || '<li>No recommendations.</li>'}</ul>
        `,
        indicator: (m.readiness_score || 0) >= 85 ? 'green' : ((m.readiness_score || 0) >= 65 ? 'orange' : 'red')
      });
    }, __('Analysis'));

    frm.add_custom_button(__('Diagnose'), async () => {
      const r = await frm.call('diagnose_template');
      const m = r.message || {};
      const issues = (m.issues || []).length ? `<ul>${(m.issues || []).map(x => `<li>${frappe.utils.escape_html(x)}</li>`).join('')}</ul>` : '<p>No structural issues detected.</p>';
      frappe.msgprint({
        title: __('Template Diagnosis'),
        message: `
          <p><strong>Status:</strong> ${frappe.utils.escape_html(m.status || 'ok')}</p>
          <p><strong>Sheets:</strong> ${frappe.utils.escape_html((m.sheet_names || []).join(', '))}</p>
          <p><strong>Row Mappings:</strong> ${m.row_mapping_count || 0}</p>
          <p><strong>Column Mappings:</strong> ${m.column_mapping_count || 0}</p>
          ${issues}
        `,
        indicator: m.status === 'ok' ? 'green' : 'orange'
      });
    }, __('Analysis'));

    frm.add_custom_button(__('Mapping Summary'), async () => {
      const r = await frm.call('mapping_summary');
      const m = r.message || {};
      let types = Object.entries(m.by_type || {}).map(([k,v]) => `<li>${frappe.utils.escape_html(k)}: ${v}</li>`).join('');
      let missing = (m.rows_without_accounts || []).slice(0, 15).map(x => `<li>${frappe.utils.escape_html(x)}</li>`).join('');
      frappe.msgprint({
        title: __('Mapping Summary'),
        message: `
          <p><strong>Total Rows:</strong> ${m.total_rows || 0}</p>
          <p><strong>Columns:</strong> ${m.column_count || 0}</p>
          <p><strong>Has Layout:</strong> ${(m.has_layout_json || 0) ? 'Yes' : 'No'}</p>
          <p><strong>Rows by Type</strong></p>
          <ul>${types || '<li>No rows</li>'}</ul>
          <p><strong>Rows without account mapping</strong></p>
          <ul>${missing || '<li>None</li>'}</ul>
        `
      });
    }, __('Analysis'));

    frm.add_custom_button(__('Preview'), async () => {
      const d = new frappe.ui.Dialog({
        title: __('Preview MIS Template'),
        fields: [
          {fieldname:'company', fieldtype:'Link', options:'Company', label:'Company', reqd:1},
          {fieldname:'from_date', fieldtype:'Date', label:'From Date', reqd:1},
          {fieldname:'to_date', fieldtype:'Date', label:'To Date', reqd:1},
          {fieldname:'mode', fieldtype:'Select', options:`Actual
Budget
Both`, label:'Mode', default:'Actual'},
        ],
        primary_action_label: __('Render'),
        primary_action: async (vals) => {
          const res = await frm.call('render_html', vals);
          const html = res.message && res.message.html ? res.message.html : '<div class="text-muted">No HTML</div>';
          const w = window.open('', '_blank');
          w.document.write(html);
          w.document.close();
        }
      });
      d.show();
    }, __('Analysis'));
  }
});
