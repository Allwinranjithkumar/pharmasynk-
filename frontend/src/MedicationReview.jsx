import { useState } from 'react';
import AsyncSelect from 'react-select/async';

import { searchDrugs } from './api';
import { InteractionList, SafetyAlerts } from './Safety';

function MedicationReview({ activeMedications, setActiveMedications, check }) {
  const { interactions, adrs } = check;
  const [selectedValue, setSelectedValue] = useState(null);

  const handleDrugSelected = (selectedOption) => {
    if (selectedOption) {
      if (!activeMedications.some(d => d.drugbank_id === selectedOption.drug.drugbank_id)) {
        setActiveMedications([...activeMedications, selectedOption.drug]);
      }
    }
    setSelectedValue(null);
  };
  
  // Only a completed check may say that nothing was found
  const emptyMessage = (what) => {
    if (check.status === 'idle') return 'No medicines to check.';
    return check.status === 'ok' ? `The drug database lists no ${what} for the medicines that were checked.` : null;
  };

  return (
    <div className="medication-review-container-grid">
      
      <div className="full-row"><SafetyAlerts check={check} /></div>

      {/* COLUMN 1: Drug List */}
      <div className="medication-list-panel">
        <h3>Drug Treatment Chart</h3>
        <div className="drug-search-box">
          <label>Add Drug (by Generic Name):</label>
          <AsyncSelect
            loadOptions={searchDrugs}
            onChange={handleDrugSelected}
            value={selectedValue}
            placeholder="Type at least 3 letters..."
          />
        </div>
        
        <table className="active-meds-table">
          <thead>
            <tr>
              <th>Drug Name</th>
              <th style={{width: '100px', textAlign: 'center'}}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {activeMedications.map((drug, index) => (
              <tr key={index}>
                <td>{drug.name}</td>
                <td style={{textAlign: 'center'}}>
                  <button 
                    className="remove-btn"
                    onClick={() => setActiveMedications(
                      activeMedications.filter((_, i) => i !== index)
                    )}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* COLUMN 2: Interactions (Grouped) */}
      <div className="interaction-panel">
        <h3>Drug-Drug Interactions</h3>
        
        <div className="interaction-results">
          {interactions.length === 0 && <p className="no-interactions">{emptyMessage('interactions')}</p>}
          <InteractionList interactions={interactions} />
        </div>
      </div>
      
      {/* COLUMN 3: ADR Panel */}
      <div className="interaction-panel adr-panel">
        <h3>Potential Adverse Reactions</h3>
        <div className="interaction-results">
          {adrs.length === 0 && <p className="no-interactions">{emptyMessage('side effects')}</p>}
          {adrs.map((adr, index) => (
            <div key={index} className="adr-card">
              <strong>{adr.drug_name}</strong>
              <p>{adr.adr_term}</p>
            </div>
          ))}
        </div>
      </div>

    </div>
  );
}

export default MedicationReview;
