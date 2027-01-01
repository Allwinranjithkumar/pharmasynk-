import { useState } from 'react';
import { api, showError } from './api';

const numberOrNull = (value) => (value === '' || value == null ? null : Number(value));

// --- FORCE WHITE STYLES ---
const cleanInputStyle = {
    width: '100%',
    backgroundColor: '#ffffff', 
    color: '#333333', 
    border: '1px solid #ccc', 
    padding: '8px 10px', 
    borderRadius: '4px',
    fontSize: '1rem',
    fontFamily: 'inherit'
};

function PatientProfileForm({ patient, setPatient, onSaved, localPatientId }) {
  const [isSaving, setIsSaving] = useState(false);

  // Handle Input Changes
  const handleChange = (e) => {
    setPatient({ ...patient, [e.target.name]: e.target.value });
  };

  const handleSave = () => {
    if (!localPatientId) return;
    setIsSaving(true);
    
    const profile = {
      ...patient,
      age: numberOrNull(patient.age),
      weight_kg: numberOrNull(patient.weight_kg),
      allergies: patient.allergy_status === 'recorded' ? (patient.allergies || '').trim() : null,
    };
    api.put(`/patient/${localPatientId}/profile`, profile)
      .then(() => {
        setPatient(profile);
        onSaved(profile);
        alert("Patient Profile Updated!");
      })
      .catch(showError('The profile was not saved.'))
      .finally(() => setIsSaving(false));
  };

  if (!patient) return <div>Loading...</div>;

  return (
    <div className="profile-form-container">
      <h3>Patient Demographics</h3>
      
      <div className="form-grid">
        <div className="form-group">
          <label>First Name:</label>
          <input 
            name="first_name" 
            value={patient.first_name || ''} 
            onChange={handleChange} 
            style={cleanInputStyle} // Applied Fix
          />
        </div>
        
        <div className="form-group">
          <label>Last Name:</label>
          <input 
            name="last_name" 
            value={patient.last_name || ''} 
            onChange={handleChange} 
            style={cleanInputStyle} // Applied Fix
          />
        </div>

        <div className="form-group">
          <label>Age (Years):</label>
          <input 
            name="age" 
            type="number" 
            value={patient.age ?? ''} 
            onChange={handleChange} 
            style={cleanInputStyle} 
          />
        </div>

        <div className="form-group">
          <label>Sex / Gender:</label>
          <select 
            name="sex" 
            value={patient.sex || ''} 
            onChange={handleChange}
            style={cleanInputStyle}
          >
            <option value="">Select...</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
          </select>
        </div>

        <div className="form-group full-width">
          <label>Weight (kg):</label>
          <input 
            name="weight_kg" 
            type="number" 
            value={patient.weight_kg ?? ''} 
            onChange={handleChange} 
            style={cleanInputStyle} 
          />
        </div>

        <div className="form-group full-width">
          <label style={{color: '#2c3e50', fontWeight: 'bold'}}>Diagnosis (Primary & Secondary):</label>
          <textarea 
            name="diagnosis" 
            value={patient.diagnosis || ''} 
            onChange={handleChange} 
            rows="3" 
            placeholder="e.g. Hypertension, Type 2 Diabetes Mellitus, CKD Stage 3..."
            style={{...cleanInputStyle, borderColor: '#3498db'}} 
          />
        </div>

        <div className="form-group full-width">
          <label htmlFor="allergy_status">Allergies:</label>
          <select id="allergy_status" name="allergy_status" value={patient.allergy_status} onChange={handleChange} style={cleanInputStyle}>
            <option value="not_asked">Not asked yet</option>
            <option value="none_known">Asked: no known allergies</option>
            <option value="recorded">Has allergies (list them)</option>
          </select>
          {patient.allergy_status === 'recorded' && (
            <textarea
              name="allergies"
              aria-label="List of allergies"
              value={patient.allergies || ''}
              onChange={handleChange}
              rows="2"
              placeholder="Separate with commas, e.g. Penicillin (rash), sulfa drugs"
              style={{...cleanInputStyle, marginTop: '8px'}}
            />
          )}
        </div>
      </div>

      <button className="save-btn" onClick={handleSave} disabled={isSaving} style={{marginTop: '20px'}}>
        {isSaving ? 'Saving...' : 'Save Profile'}
      </button>
    </div>
  );
}

export default PatientProfileForm;
