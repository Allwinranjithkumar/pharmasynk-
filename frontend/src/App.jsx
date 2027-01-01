import { useEffect, useState } from 'react';
import './App.css';
import PatientRoster from './PatientRoster';
import Prescription from './Prescription';
import MedicationReview from './MedicationReview';
import LabResults from './LabResults';
import Histories from './Histories';
import CarePlan from './CarePlan';
import PatientProfileForm from './PatientProfileForm';
import DischargeSummary from './DischargeSummary';
import Monograph from './Monograph';
import ChangeHistory from './ChangeHistory';
import Login from './Login';
import { api, isSignedIn, showError, signOut, whenSignedOut } from './api';
import { allergyText, createEmptyPrescriptionRow } from './util';
import useSafetyCheck from './useSafetyCheck';

const defaultHistoryState = {
  medical_history: '', medication_history: '', family_history: '',
  social_history: { alcohol: '', smoker: '', diet: '', occupation: '' }
};

const defaultPatientState = {
  first_name: '', last_name: '', age: '', sex: '', weight_kg: '', allergy_status: 'not_asked', allergies: '', diagnosis: ''
};

const TABS = [
  ['profile', 'Profile'], ['prescription', 'Prescription'], ['meds', 'Meds Review'], ['labs', 'Lab Results'],
  ['history', 'Histories'], ['plan', 'Pharmacotherapy Care Plan'], ['discharge', 'Discharge Plan'],
  ['monograph', 'Drug Monograph'], ['changes', 'Change History'],
];

function App() {
  const [status, setStatus] = useState(null);
  const [user, setUser] = useState(null);
  const [isStarting, setIsStarting] = useState(isSignedIn);

  useEffect(() => {
    whenSignedOut(() => setUser(null));
    api.get('/status').then((res) => setStatus(res.data)).catch(() => setStatus({ status: 'down' }));
    if (isSignedIn()) {
      api.get('/me').then((res) => setUser(res.data)).catch(() => {}).finally(() => setIsStarting(false));
    }
  }, []);

  return (
    <>
      <div className="site-notice">For teaching and demonstration. Not for clinical use.</div>
      {status?.demo && <div className="site-notice demo">Demo: the drugs, effects and patients shown here are made up.</div>}
      {status?.status === 'down' && <div className="notice notice-danger" role="alert">The server is not available. Try again in a minute.</div>}
      {user ? <Workspace user={user} />
        : !isStarting && <Login onSignedIn={setUser} showDemoLogin={status?.default_demo_login} />}
    </>
  );
}

function Workspace({ user }) {
  const [patientLoaded, setPatientLoaded] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [loadedEmrId, setLoadedEmrId] = useState('');

  const [localPatientId, setLocalPatientId] = useState(null);
  const [patient, setPatient] = useState(defaultPatientState); // as saved
  const [profileDraft, setProfileDraft] = useState(defaultPatientState); // as typed on the Profile tab
  
  const [activeMedications, setActiveMedications] = useState([]);
  const [historyFormData, setHistoryFormData] = useState(defaultHistoryState);
  const [pastPlans, setPastPlans] = useState([]);
  const check = useSafetyCheck(localPatientId, activeMedications, `${patient.allergy_status}|${patient.allergies}`);

  const [prescriptionRows, setPrescriptionRows] = useState([createEmptyPrescriptionRow()]);
  const [prescriptionNotes, setPrescriptionNotes] = useState('');
  
  const [currentPrescriptionId, setCurrentPrescriptionId] = useState(null);

  const [activeTab, setActiveTab] = useState('profile');

  const handleLoadPatient = (selectedPatient) => {
    const emrId = selectedPatient.emr_patient_id || selectedPatient.emr_id;
    if (!emrId) {
        alert("This patient has no IP/OP number.");
        return;
    }

    setIsLoading(true);
    setLoadedEmrId(emrId);

    api.get('/patient', { params: { emr_id: emrId } })
      .then(response => {
        const { patient_id, profile, history_data, social_data } = response.data;
        
        setLocalPatientId(patient_id);
        setPatient(profile);
        setProfileDraft(profile);
        
        setPrescriptionRows([createEmptyPrescriptionRow()]);
        setPrescriptionNotes('');
        setCurrentPrescriptionId(null);

        setHistoryFormData({
          medical_history: history_data?.medical_history || '',
          medication_history: history_data?.medication_history || '',
          family_history: history_data?.family_history || '',
          social_history: {
            alcohol: social_data?.alcohol || '',
            smoker: social_data?.smoker || '',
            diet: social_data?.diet || '',
            occupation: social_data?.occupation || ''
          }
        });

        return api.get(`/careplans/${patient_id}`);
      })
      .then(response => {
        setPastPlans(response.data || []);
        setActiveMedications([]); 
        setIsLoading(false);
        setPatientLoaded(true);
        setActiveTab('profile'); 
      })
      .catch(error => {
        showError('The patient could not be opened.')(error);
        setIsLoading(false);
      });
  };

  const handleUnloadPatient = () => {
    setPatientLoaded(false);
    setLoadedEmrId('');
    setLocalPatientId(null);
    setPatient(defaultPatientState);
    setProfileDraft(defaultPatientState);
    setActiveMedications([]);
    setPastPlans([]);
    setHistoryFormData(defaultHistoryState);
    
    setPrescriptionRows([createEmptyPrescriptionRow()]);
    setPrescriptionNotes('');
    setCurrentPrescriptionId(null);
  };

  const renderTabContent = () => {
    switch (activeTab) {
      case 'profile':
        return <PatientProfileForm patient={profileDraft} setPatient={setProfileDraft} onSaved={setPatient} localPatientId={localPatientId} />;
      
      case 'prescription':
        return <Prescription 
                  localPatientId={localPatientId} 
                  setActiveTab={setActiveTab} 
                  setActiveMedications={setActiveMedications}
                  rows={prescriptionRows}
                  setRows={setPrescriptionRows}
                  doctorNotes={prescriptionNotes}
                  setDoctorNotes={setPrescriptionNotes}
                  currentPrescriptionId={currentPrescriptionId}
                  setCurrentPrescriptionId={setCurrentPrescriptionId}
               />;
               
      case 'meds':
        return <MedicationReview activeMedications={activeMedications} setActiveMedications={setActiveMedications} check={check} />;
      
      case 'labs':
        return <LabResults localPatientId={localPatientId} check={check} />;
      
      case 'history':
        return <Histories localPatientId={localPatientId} formData={historyFormData} setFormData={setHistoryFormData} />;
      
      case 'plan':
        return <CarePlan 
                  localPatientId={localPatientId} 
                  pastPlans={pastPlans} 
                  setPastPlans={setPastPlans} 
                  activeMedications={activeMedications} 
                  check={check}
                  doctorNotes={prescriptionNotes}
                  patientProfile={patient} 
                  emrId={loadedEmrId}
                  
                  // To clear the draft
                  setActiveMedications={setActiveMedications}
                  setDoctorNotes={setPrescriptionNotes}
               />;
      
      case 'discharge':
        return <DischargeSummary localPatientId={localPatientId} patientProfile={{ ...patient, emr_id: loadedEmrId }} />;
      
      case 'monograph':
        return <Monograph />;

      case 'changes':
        return <ChangeHistory localPatientId={localPatientId} />;

      default:
        return null;
    }
  };

  return (
    <div className="app-container">
      <div className="user-bar">
        <span>Signed in as <strong>{user.full_name}</strong></span>
        <button className="edit-btn" onClick={signOut}>Sign out</button>
      </div>
      {!patientLoaded ? (
        <PatientRoster onPatientSelect={handleLoadPatient} isOpening={isLoading} />
      ) : (
        <>
          <header className="patient-header">
            <div style={{width: '100%'}}>
              <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                  <h1 style={{margin: 0}}>{patient.first_name} {patient.last_name}</h1>
                  <button onClick={handleUnloadPatient} className="back-to-roster-btn">← Back to Roster</button>
              </div>
              
              <div className="patient-vitals" style={{marginTop: '10px'}}>
                <span><strong>ID:</strong> {loadedEmrId}</span>
                <span><strong>Age:</strong> {patient.age != null ? `${patient.age} Yrs` : 'Not recorded'}</span>
                <span><strong>Weight:</strong> {patient.weight_kg != null ? `${patient.weight_kg} kg` : 'Not recorded'}</span>
                <span><strong>Allergies:</strong> <strong style={{color: patient.allergy_status === 'none_known' ? 'inherit' : '#ff8a8a'}}>{allergyText(patient)}</strong></span>
              </div>

              <div style={{marginTop: '15px', paddingTop: '10px', borderTop: '1px solid rgba(255,255,255,0.2)', display: 'flex', flexDirection: 'column'}}>
                  <span style={{fontSize: '0.85em', textTransform: 'uppercase', letterSpacing: '1px', opacity: 0.8, marginBottom: '4px'}}>Primary Diagnosis:</span>
                  <span style={{fontSize: '1.4em', fontWeight: 'bold', lineHeight: '1.3'}}>
                      {patient.diagnosis || "No Diagnosis Recorded"}
                  </span>
              </div>
            </div>
          </header>
          
          <main className="dashboard-tabs">
            <div className="tab-nav">
              {TABS.map(([id, label]) => (
                <button key={id} className={activeTab === id ? 'tab-button active' : 'tab-button'} onClick={() => setActiveTab(id)}>{label}</button>
              ))}
            </div>
            
            <div className="tab-content">
              {renderTabContent()}
            </div>
          </main>
        </>
      )}
    </div>
  );
}

export default App;
