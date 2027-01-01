import { useCallback, useEffect, useState } from 'react';
import AsyncSelect from 'react-select/async';

import { api, saveWithAllergyCheck, searchDrugs, showError } from './api';
import { createEmptyPrescriptionRow as createEmptyRow, formatTime, groupByDay } from './util';

const customSelectStyles = {
  control: (provided) => ({ ...provided, minHeight: '38px', border: '1px solid #ccc', boxShadow: 'none' }),
  menu: (provided) => ({ ...provided, zIndex: 9999 }),
  container: (provided) => ({ ...provided, width: '100%' })
};

const cleanInputStyle = {
    width: '100%',
    backgroundColor: '#ffffff', 
    color: '#333333', 
    border: '1px solid #ccc', 
    padding: '8px 10px', 
    borderRadius: '4px',
    fontSize: '0.95rem',
    fontFamily: 'inherit'
};

function Prescription({ 
  localPatientId, 
  setActiveTab, 
  setActiveMedications,
  rows, 
  setRows, 
  doctorNotes, 
  setDoctorNotes,
  currentPrescriptionId,
  setCurrentPrescriptionId
}) {
  
  const [history, setHistory] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const loadHistory = useCallback(() => {
    api.get(`/patient/${localPatientId}/prescription_history`)
      .then(res => setHistory(res.data))
      .catch(showError('Past prescriptions could not be loaded.'));
  }, [localPatientId]);

  useEffect(loadHistory, [loadHistory]);

  const handleRowChange = (index, field, value) => {
    const newRows = [...rows];
    newRows[index] = { ...newRows[index], [field]: value };
    setRows(newRows);
  };

  const handleBfAfChange = (index, value) => handleRowChange(index, 'bf_af', rows[index].bf_af === value ? '' : value);

  const handleGenericSelect = (index, option) => {
    setRows(rows.map((row, i) => (
      i === index ? { ...row, generic_name: option?.label || '', drugbank_id: option?.id || '' } : row
    )));
  };

  const addRow = () => setRows([...rows, createEmptyRow()]);
  const removeRow = (index) => {
    if (rows.length > 1) setRows(rows.filter((_, i) => i !== index));
  };

  const handleNewPrescription = () => {
      if (rows.some(r => r.generic_name) && window.confirm("Start a fresh prescription? Any unsaved changes to the current form will be lost.") === false) {
          return;
      }
      setRows([createEmptyRow()]);
      setDoctorNotes('');
      setCurrentPrescriptionId(null); 
      setActiveMedications([]);
      window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleSave = async (targetTab = null) => {
    if (!localPatientId) return;
    const validRows = rows.filter(r => r.generic_name);
    if (validRows.length === 0) {
      alert("Please add at least one drug with a Generic Name.");
      return;
    }
    if (rows.some(r => !r.generic_name && (r.brand_name || r.dose || r.instructions))) {
      alert("One row has details but no Generic Name. Choose the drug, or remove the row.");
      return;
    }

    setIsLoading(true);
    try {
      const res = await saveWithAllergyCheck((allergy_override) => {
        const payload = { items: validRows, doctor_notes: doctorNotes, allergy_override };
        return currentPrescriptionId
          ? api.put(`/prescription/${currentPrescriptionId}`, payload)
          : api.post(`/patient/${localPatientId}/prescription`, payload);
      });
      if (!res) return; // stopped at the allergy alert

      // Changing this also starts the safety check
      setActiveMedications(validRows.map(r => ({ ...r, name: r.generic_name })));
      loadHistory();
      alert(currentPrescriptionId ? "Prescription Updated!" : "Prescription Saved!");
      if (targetTab) {
        setCurrentPrescriptionId(res.data.prescription_id);
        setActiveTab(targetTab);
      } else {
        setRows([createEmptyRow()]);
        setDoctorNotes('');
        setCurrentPrescriptionId(null);
      }
    } catch (error) {
      showError('The prescription was not saved.')(error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleLoadPast = (prescription) => {
    if(window.confirm("Load this prescription? This will replace current entries.")) {
        setRows(prescription.items);
        setDoctorNotes(prescription.doctor_notes || '');
        setCurrentPrescriptionId(prescription.prescription_id);
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleDelete = (id) => {
      if (window.confirm("Are you sure you want to delete this prescription history?")) {
          api.delete(`/prescription/${id}`)
            .then(() => {
                setHistory(history.filter(h => h.prescription_id !== id));
                if (currentPrescriptionId === id) {
                    setCurrentPrescriptionId(null);
                    setRows([createEmptyRow()]);
                    setDoctorNotes('');
                }
            })
            .catch(showError('The prescription was not deleted.'));
      }
  };

  return (
    <div className="prescription-container">
      <style>{`
        .custom-checkbox {
          appearance: none; -webkit-appearance: none; background-color: #fff; margin: 0;
          font: inherit; color: currentColor; width: 18px; height: 18px;
          border: 2px solid #555; border-radius: 3px; display: grid; place-content: center;
          margin-right: 8px; cursor: pointer;
        }
        .custom-checkbox::before {
          content: ""; width: 10px; height: 10px; transform: scale(0);
          transition: 100ms transform ease-in-out; box-shadow: inset 1em 1em #2980b9;
          transform-origin: center; clip-path: polygon(14% 44%, 0 65%, 50% 100%, 100% 16%, 80% 0%, 43% 62%);
        }
        .custom-checkbox:checked::before { transform: scale(1); }
      `}</style>

      {/* --- EDITOR SECTION --- */}
      <div className="prescription-editor" style={{marginBottom: '40px'}}>
        
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '2px solid #eee', paddingBottom: '10px', marginBottom: '20px'}}>
            <h3 style={{margin: 0}}>Doctor's Prescription Entry</h3>
            <button onClick={handleNewPrescription} className="load-btn" style={{backgroundColor: '#e67e22', fontSize: '0.9em', padding: '8px 16px'}}>
                + New Prescription
            </button>
        </div>
        
        <div> 
          <table className="roster-table" style={{fontSize: '0.9rem', width: '100%', tableLayout: 'fixed'}}>
            <thead>
              <tr style={{backgroundColor: '#f8f9fa', color: '#555'}}>
                <th style={{width: '3%', padding: '12px 5px', textAlign:'center'}}>S.No</th>
                <th style={{width: '9%', padding: '12px 8px'}}>Date</th>
                <th style={{width: '12%', padding: '12px 8px'}}>Brand</th>
                <th style={{width: '16%', padding: '12px 8px'}}>Generic Name</th>
                <th style={{width: '7%', padding: '12px 8px'}}>Dose</th>
                <th style={{width: '8%', padding: '12px 8px'}}>Route</th>
                <th style={{width: '7%', padding: '12px 8px'}}>Freq</th>
                <th style={{width: '9%', padding: '12px 8px', textAlign: 'center'}}>BF / AF</th>
                <th style={{width: '10%', padding: '12px 8px'}}>Time</th>
                <th style={{width: '15%', padding: '12px 8px'}}>Instructions</th>
                <th style={{width: '4%', padding: '12px 8px'}}></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index} style={{borderBottom: '1px solid #eee'}}>
                  <td style={{textAlign: 'center', padding: '12px 5px', verticalAlign: 'top', paddingTop: '15px', fontWeight: 'bold', color: '#777'}}>{index + 1}</td>
                  
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <input type="date" value={row.date} onChange={e => handleRowChange(index, 'date', e.target.value)} style={cleanInputStyle} />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <input type="text" value={row.brand_name} onChange={e => handleRowChange(index, 'brand_name', e.target.value)} placeholder="Brand..." style={cleanInputStyle} />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <AsyncSelect
                      loadOptions={searchDrugs}
                      onChange={opt => handleGenericSelect(index, opt)}
                      value={row.generic_name ? { label: row.generic_name, value: row.generic_name } : null}
                      styles={customSelectStyles}
                      placeholder="Search..."
                    />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <input value={row.dose} onChange={e => handleRowChange(index, 'dose', e.target.value)} placeholder="500mg" style={cleanInputStyle} />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                      <select value={row.route} onChange={e => handleRowChange(index, 'route', e.target.value)} style={cleanInputStyle}>
                          <option value="">Select</option>
                          <option value="PO">PO (Oral)</option>
                          <option value="IV">IV</option>
                          <option value="IM">IM</option>
                          <option value="SC">SC</option>
                          <option value="Topical">Topical</option>
                          <option value="Inhale">Inhale</option>
                          <option value="PR">Rectal</option>
                      </select>
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <input value={row.frequency} onChange={e => handleRowChange(index, 'frequency', e.target.value)} placeholder="1-0-1" style={cleanInputStyle} />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top', textAlign: 'center'}}>
                    <div style={{display: 'flex', flexDirection: 'column', gap: '8px', alignItems: 'flex-start', paddingLeft: '12px'}}>
                        <label style={{fontSize: '0.85em', cursor: 'pointer', display: 'flex', alignItems: 'center', color: '#333'}}>
                            <input type="checkbox" checked={row.bf_af === 'Before'} onChange={() => handleBfAfChange(index, 'Before')} className="custom-checkbox" /> BF (Before)
                        </label>
                        <label style={{fontSize: '0.85em', cursor: 'pointer', display: 'flex', alignItems: 'center', color: '#333'}}>
                            <input type="checkbox" checked={row.bf_af === 'After'} onChange={() => handleBfAfChange(index, 'After')} className="custom-checkbox" /> AF (After)
                        </label>
                    </div>
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <input value={row.time} onChange={e => handleRowChange(index, 'time', e.target.value)} placeholder="8am..." style={cleanInputStyle} />
                  </td>
                  <td style={{padding: '8px', verticalAlign: 'top'}}>
                    <textarea rows={2} value={row.instructions} onChange={e => handleRowChange(index, 'instructions', e.target.value)} placeholder="Instructions..." style={{...cleanInputStyle, resize: 'vertical', minHeight: '38px'}} />
                  </td>
                  <td style={{padding: '8px', textAlign: 'center', verticalAlign: 'top', paddingTop: '12px'}}>
                    <button onClick={() => removeRow(index)} className="delete-btn" style={{padding: '5px 10px'}}>×</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        
        <button onClick={addRow} className="add-row-btn" style={{marginTop: '15px', width: '100%', padding: '12px'}}>+ Add Another Drug</button>

        <div style={{marginTop: '30px'}}>
            <label style={{display: 'block', marginBottom: '8px', fontSize: '1.1rem', fontWeight: '500'}}>Doctor's Clinical Notes:</label>
            <textarea 
                rows="4" 
                value={doctorNotes} 
                onChange={e => setDoctorNotes(e.target.value)} 
                placeholder="Enter clinical observations, diagnosis notes, or specific instructions for the pharmacist..."
                style={{width: '100%', padding: '12px', border: '1px solid #ccc', borderRadius: '6px', fontFamily: 'inherit', fontSize: '1rem'}}
            />
        </div>

        <div className="editor-buttons" style={{marginTop: '30px', display: 'flex', gap: '15px', justifyContent: 'flex-end', borderTop: '1px solid #eee', paddingTop: '20px'}}>
            <button onClick={() => handleSave(null)} disabled={isLoading} className="save-btn" style={{backgroundColor: '#8e44ad', padding: '12px 24px'}}>
                {currentPrescriptionId ? 'Update' : 'Save'}
            </button>
            <button onClick={() => handleSave('meds')} disabled={isLoading} className="load-btn" style={{backgroundColor: '#3498db', padding: '12px 24px'}}>
                Check Interactions (Meds Review) →
            </button>
            <button onClick={() => handleSave('plan')} disabled={isLoading} className="load-btn" style={{backgroundColor: '#27ae60', padding: '12px 24px'}}>
                Finalize Pharmacotherapy Plan →
            </button>
        </div>
      </div>

      {/* --- HISTORY SECTION --- */}
      <div className="prescription-history-section" style={{borderTop: '3px solid #eee', paddingTop: '20px', backgroundColor: '#fafafa', padding: '20px', borderRadius: '8px'}}>
        <h3 style={{marginTop: 0, color: '#444'}}>Past Prescriptions History</h3>
        
        {history.length === 0 ? (
            <p style={{color:'#888', fontStyle: 'italic'}}>No prescription history found for this patient.</p>
        ) : (
            <div className="history-list">
              {groupByDay(history).map(([dateKey, items]) => (
                <div key={dateKey} style={{marginBottom: '30px'}}>
                  <h4 style={{backgroundColor: '#e2e8f0', padding: '8px 12px', borderRadius: '4px', color: '#2c3e50', borderLeft: '5px solid #3498db', margin: '0 0 15px 0'}}>
                    {dateKey}
                  </h4>

                  <div style={{display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(250px, 1fr))', gap: '20px'}}>
                    {items.map(p => (
                        <div key={p.prescription_id} className="history-card" style={{backgroundColor: '#fff', border: '1px solid #ddd', padding: '15px', borderRadius: '8px', boxShadow: '0 2px 4px rgba(0,0,0,0.05)'}}>
                            <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px'}}>
                                <strong style={{color: '#2980b9', fontSize: '1.1em'}}>
                                    {formatTime(p.created_at)}
                                </strong>
                                <span style={{fontSize: '0.85em', backgroundColor: '#eef2f3', padding: '4px 8px', borderRadius: '4px', fontWeight: 'bold'}}>{p.items.length} Drugs</span>
                            </div>
                            
                            <p style={{fontSize: '0.9em', color: '#666', marginBottom: '15px', height: '40px', overflow: 'hidden', textOverflow: 'ellipsis'}}>
                                {p.doctor_notes || "No notes provided."}
                            </p>
                            {p.allergy_override && <p className="notice notice-warning"><strong>Saved despite an allergy alert:</strong> {p.allergy_override}</p>}
                            
                            <div style={{display: 'flex', gap: '10px'}}>
                                <button onClick={() => handleLoadPast(p)} className="edit-btn" style={{flex: 1, textAlign: 'center', padding: '8px'}}>Load</button>
                                <button onClick={() => handleDelete(p.prescription_id)} className="delete-btn" style={{padding: '8px 12px', flex: '0 0 auto'}} title="Delete">Del</button>
                            </div>
                        </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
        )}
      </div>
    </div>
  );
}

export default Prescription;
