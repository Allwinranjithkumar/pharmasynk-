import { useCallback, useEffect, useState } from 'react';
import { api, showError } from './api';
import { LabWarningList, SafetyAlerts } from './Safety';
import { formatDate } from './util';

// --- 1. DEFINE ALL FIELDS ---
const LAB_SECTIONS = {
  hematology: {
    title: "Hematology",
    fields: [
      { key: 'rbc', label: 'RBC', normal: '4.5-5.5 x10^3/µL' },
      { key: 'wbc', label: 'WBC', normal: '4-11 x10^3/µL' },
      { key: 'dlc', label: 'DLC (N/L/M/EB)', normal: '' },
      { key: 'platelets', label: 'Platelets', normal: '150-400 x10^3/µL' },
      { key: 'hb', label: 'Hb', normal: '13-17 g/dl' },
      { key: 'pcv_hct', label: 'PCV/HCT', normal: '40-50%' },
      { key: 'mcv', label: 'MCV', normal: '80-100 Fl' },
      { key: 'mch', label: 'MCH', normal: '27-32 PG' },
      { key: 'esr', label: 'ESR', normal: '3-10mm' },
    ]
  },
  urine: {
    title: "Urine Routine",
    fields: [
      { key: 'u_colour', label: 'Colour', normal: '' },
      { key: 'u_sg', label: 'S.Gravity', normal: '' },
      { key: 'u_glucose', label: 'Glucose/Xylose', normal: '' },
      { key: 'u_ketones', label: 'Ketones', normal: '' },
      { key: 'u_proteins', label: 'Proteins', normal: '' },
      { key: 'u_rbc', label: 'RBC', normal: '' },
      { key: 'u_wbc', label: 'WBC', normal: '' },
      { key: 'u_epithelial', label: 'Epithelial Cells', normal: '' },
      { key: 'u_pus', label: 'Pus Cells', normal: '' },
      { key: 'u_casts', label: 'Casts/Crystals/Bacteria', normal: '' },
      { key: 'u_blood', label: 'Blood Myoglobin', normal: '' },
    ]
  },
  plasma: {
    title: "Plasma",
    fields: [
      { key: 'aptt', label: 'APTT', normal: '' },
      { key: 'pt_inr', label: 'PT Test / INR', normal: '11-15 Sec' },
    ]
  },
  stool: {
    title: "Stool",
    fields: [
      { key: 's_occult', label: 'Occult Blood', normal: '' },
      { key: 's_fat', label: 'Fat Globules', normal: '' },
      { key: 's_culture', label: 'Stool Cultures', normal: '' },
    ]
  },
  lipid: {
    title: "Lipid Profile",
    fields: [
      { key: 'chol_tot', label: 'T.Cholesterol', normal: '< 200 mg/dl' },
      { key: 'tg', label: 'TG', normal: '< 150 mg/dl' },
      { key: 'ldl', label: 'LDL', normal: '< 130 mg/dl' },
      { key: 'hdl', label: 'HDL', normal: '> 40 mg/dl' },
    ]
  },
  biochem: {
    title: "Clinical Biochemistry",
    fields: [
      { key: 'fbs', label: 'FBS', normal: '70-110 mg/dl' },
      { key: 'rbs', label: 'RBS', normal: '70-149 mg/dl' },
      { key: 'glycosyl_hb', label: 'Glycosyl.Hb', normal: '3.8-6.3 %' },
      { key: 'urea', label: 'Urea', normal: '14-40 mg/dl' },
      { key: 'creatinine', label: 'Creatinine', normal: '0.8 – 1.25 mg/dl' },
      { key: 'uric_acid', label: 'Uric Acid', normal: '2-7 mg/dl' },
      { key: 'sodium', label: 'Sodium', normal: '135-145 mEq/L' },
      { key: 'potassium', label: 'Potassium', normal: '3.5-4.5 mEq/L' },
      { key: 'bicarbonate', label: 'Bicarbonate', normal: '20-25 mEq/L' },
      { key: 'chloride', label: 'Chloride', normal: '96-106 mEq/L' },
      { key: 'calcium', label: 'Tot.Calcium', normal: '8.8-10.2 mg/dl' },
      { key: 'protein_tot', label: 'Tot.Proteins', normal: '6.4-8.3 g/dl' },
      { key: 'albumin', label: 'Albumin', normal: '3.4-4.8 g/dl' },
      { key: 'globulin', label: 'Globulin', normal: '1.8-3.6 g/dl' },
      { key: 'bili_t', label: 'T.Bilirubin', normal: '0.2-1.0 mg/dl' },
      { key: 'bili_d', label: 'D.Bilirubin', normal: '0-0.2 mg/dl' },
      { key: 'bili_ind', label: 'Ind.Bilirubin', normal: '0.2-0.8 mg/dl' },
      { key: 'ast_sgot', label: 'AST/SGOT', normal: '5-38 U/L' },
      { key: 'alt_sgpt', label: 'ALT/SGPT', normal: '5-41 U/L' },
      { key: 'alp', label: 'ALP', normal: '40-129 U/L' },
      { key: 'ggt', label: 'GGT', normal: '10-66 U/L' },
      { key: 'ldh', label: 'LDH', normal: '135-214 U/L' },
      { key: 'ck_total', label: 'CK Total', normal: '39-308 U/L' },
      { key: 'ck_mb', label: 'CK MB', normal: '4.94-6.73 ng/ml' },
      { key: 'troponin_t', label: 'Troponin-T', normal: '< 14 pg/ml' },
      { key: 'crp', label: 'CRP', normal: '0.5 mg/L' },
      { key: 'tsh', label: 'TSH', normal: '0.27-4.2 µIU/ml' },
      { key: 't3', label: 'T3', normal: '0.84-2.02 ng/dl' },
      { key: 'ft3', label: 'FT3', normal: '2.0-4.4 pg/dl' },
      { key: 'ft4', label: 'FT4', normal: '0.93-1.71 ng/dl' },
      { key: 'tibc', label: 'Sr.TIBC', normal: '250-450 pg/zdl' },
      { key: 'folate', label: 'Sr.Folate', normal: '3.1-17.5 ng/ml' },
      { key: 'procalcitonin', label: 'Procalcitonin', normal: '< 0.5 ng/ml' },
    ]
  }
};

const DB_TO_FORM_MAP = {
  'Potassium': ['potassium'],
  'Sodium': ['sodium'],
  'Chloride': ['chloride'],
  'Creatinine': ['creatinine'],
  'Urea': ['urea'],
  'AST/SGOT': ['ast_sgot'],
  'ALT/SGPT': ['alt_sgpt'],
  'T.Bilirubin': ['bili_t'],
  'ALP': ['alp'],
  'Platelets': ['platelets'],
  'WBC': ['wbc'],
  'Hb': ['hb'],
  'FBS': ['fbs', 'rbs'], 
  'CK Total': ['ck_total']
};

// Only these tests are compared with a range
const RANGES = {
  potassium: [3.5, 4.5], sodium: [135, 145], chloride: [96, 106], creatinine: [0.8, 1.25], urea: [14, 40],
  platelets: [150, 400], wbc: [4, 11], hb: [13, 17], ast_sgot: [5, 38], alt_sgpt: [5, 41], fbs: [70, 110],
  rbs: [70, 149], bili_t: [0.2, 1.0], alp: [40, 129], ck_total: [39, 308],
};

/** true, false, or null when the value cannot be judged here. */
const isAbnormal = (key, value) => {
  const text = String(value ?? '').replace(/,/g, '').trim();
  const number = Number(text);
  if (!text || Number.isNaN(number) || !RANGES[key]) return null;
  return number < RANGES[key][0] || number > RANGES[key][1];
};

const summarise = (labData) => {
  const entered = Object.entries(labData).filter(([, value]) => String(value ?? '').trim());
  return {
    abnormal: entered.filter(([key, value]) => isAbnormal(key, value)).map(([key, value]) => `${key}: ${value}`),
    unjudged: entered.filter(([key, value]) => isAbnormal(key, value) === null).length,
  };
};

const generateDefaultState = () => {
  const state = {};
  Object.values(LAB_SECTIONS).forEach(section => {
    section.fields.forEach(field => state[field.key] = '');
  });
  return state;
};

function LabResults({ localPatientId, check }) {
  
  const labWarnings = check.lab_warnings;
  const [isSaving, setIsSaving] = useState(false);
  const [labValues, setLabValues] = useState(generateDefaultState());
  const [pastLabPanels, setPastLabPanels] = useState([]);
  const [editingPanel, setEditingPanel] = useState(null);

  const handleLabChange = (e) => {
    setLabValues({ ...labValues, [e.target.name]: e.target.value });
  };

  const loadHistory = useCallback(() => {
    api.get(`/patient/${localPatientId}/labs`)
      .then(response => setPastLabPanels(response.data))
      .catch(showError('Past lab results could not be loaded.'));
  }, [localPatientId]);

  useEffect(loadHistory, [loadHistory]);

  const handleEditClick = (panel) => {
    setEditingPanel(panel);
    setLabValues({ ...generateDefaultState(), ...panel.lab_data });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleDeleteClick = (panelId) => {
    if (window.confirm("Delete this lab panel?")) {
      api.delete(`/labs/${panelId}`)
        .then(() => {
          setPastLabPanels(pastLabPanels.filter(p => p.lab_panel_id !== panelId));
          if (editingPanel?.lab_panel_id === panelId) handleCancelEdit();
        })
        .catch(showError('The lab panel was not deleted.'));
    }
  };

  const handleCancelEdit = () => {
    setEditingPanel(null);
    setLabValues(generateDefaultState());
  };

  const handleSaveOrUpdateLabs = () => {
    if (!Object.values(labValues).some(value => String(value).trim())) {
      alert("Enter at least one result first.");
      return;
    }
    setIsSaving(true);
    const apiCall = editingPanel 
      ? api.put(`/labs/${editingPanel.lab_panel_id}`, { lab_data: labValues })
      : api.post(`/patient/${localPatientId}/labs`, { lab_data: labValues });

    apiCall.then(() => {
      alert(editingPanel ? "Lab panel updated!" : "Lab panel saved!");
      loadHistory();
      handleCancelEdit();
    }).catch(showError('The lab panel was not saved.')).finally(() => setIsSaving(false));
  };

  const isWarningRelevant = (warning) => {
    const relevantKeys = DB_TO_FORM_MAP[warning.lab_test_name] || [];
    return relevantKeys.some(key => isAbnormal(key, labValues[key]));
  };

  return (
    <div className="lab-results-container">
      <div className="lab-input-panel">
        <h3 style={{marginTop: 0}}>
          {editingPanel ? `Editing Lab Panel (Saved: ${formatDate(editingPanel.created_at)})` : 'New Lab Entry'}
        </h3>

        {Object.entries(LAB_SECTIONS).map(([sectionKey, sectionData]) => (
          <div className="lab-section" key={sectionKey}>
            <h3>{sectionData.title}</h3>
            <div className="lab-grid">
              {sectionData.fields.map((field) => {
                const abnormal = isAbnormal(field.key, labValues[field.key]);
                
                const isFieldRelevant = labWarnings.some(w => {
                  const keys = DB_TO_FORM_MAP[w.lab_test_name] || [];
                  return keys.includes(field.key);
                });

                return (
                  <div className="lab-input-group" key={field.key}>
                    <label className={abnormal ? 'abnormal-lab' : ''}>
                      {field.label} 
                      {field.normal && <span style={{fontSize: '0.8em', fontWeight: 'normal', color: '#666', marginLeft: '5px'}}>({field.normal})</span>}
                    </label>
                    <input 
                      type="text" 
                      name={field.key} 
                      value={labValues[field.key]} 
                      onChange={handleLabChange}
                      className={isFieldRelevant && abnormal ? 'relevant-warning-input' : ''}
                    />
                  </div>
                );
              })}
            </div>
          </div>
        ))}
        
        <div className="editor-buttons">
          <button onClick={handleSaveOrUpdateLabs} disabled={isSaving} className="save-btn">
            {isSaving ? 'Saving...' : (editingPanel ? 'Update Lab Panel' : 'Save Lab Panel')}
          </button>
          {editingPanel && <button onClick={handleCancelEdit} className="cancel-btn">Cancel Edit</button>}
        </div>

        <div className="lab-history-panel">
          <h3>Past Lab Results</h3>
          <div className="history-list">
            {pastLabPanels.map(panel => {
                const { abnormal, unjudged } = summarise(panel.lab_data);

                return (
                  <div key={panel.lab_panel_id} className="history-card">
                    <div className="history-card-header">
                      <strong>Date: {formatDate(panel.created_at)}</strong>
                      
                      {/* --- BUTTONS WITH SPACING --- */}
                      <div className="card-actions" style={{display: 'flex', gap: '10px'}}>
                        <button 
                            onClick={() => handleEditClick(panel)} 
                            className="edit-btn"
                            style={{padding: '6px 12px', minWidth: '60px'}}
                        >
                            Edit
                        </button>
                        <button 
                            onClick={() => handleDeleteClick(panel.lab_panel_id)} 
                            className="delete-btn"
                            style={{padding: '6px 12px', minWidth: '60px'}}
                        >
                            Delete
                        </button>
                      </div>
                    </div>
                    
                    <div style={{marginTop: '8px', fontSize: '0.9em', color: '#666'}}>
                        {abnormal.length > 0
                          ? <span style={{color: '#d9534f'}}><strong>Abnormal:</strong> {abnormal.join(', ')}</span>
                          : <span>No abnormal values flagged.</span>}
                        {unjudged > 0 && <span> {unjudged} {unjudged === 1 ? 'result has' : 'results have'} no automatic range check.</span>}
                    </div>
                  </div>
                );
            })}
          </div>
        </div>
      </div>

      <div className="interaction-panel">
        <h3>Drug-Lab Decision Support</h3>
        <SafetyAlerts check={check} />
        {check.status === 'idle' && <p className="no-interactions">No medicines to check. Add them on the Prescription tab.</p>}
        {check.status === 'ok' && labWarnings.length === 0 && (
          <p className="no-interactions">The drug database lists no lab effects for the medicines that were checked.</p>
        )}
        <div className="interaction-results">
          <LabWarningList warnings={labWarnings} isRelevant={isWarningRelevant} />
        </div>
      </div>
    </div>
  );
}

export default LabResults;
