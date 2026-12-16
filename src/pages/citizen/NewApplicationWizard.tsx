import {CheckCircle2, Plus, Save, Trash2} from 'lucide-react';
import {useEffect, useState} from 'react';
import {Link, useSearchParams} from 'react-router-dom';
import {GisTreeMap} from '../../components/GisTreeMap';
import {useAuth} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface Jurisdiction {
  id: number;
  district: string;
  taluk: string;
  village: string;
}

interface TreeDraft {
  species: string;
  local_name: string;
  count: number;
  approximate_age_years: number;
  condition: string;
  reason_for_removal: string;
  additional_explanation: string;
}

const STEPS = [
  '1. Applicant',
  '2. Land Details',
  '3. Tree Details',
  '4. GIS Location',
  '5. Documents & Photos',
  '6. Review & Submit',
];

function createUuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `tg-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export function NewApplicationWizard() {
  const {user} = useAuth();
  const [searchParams] = useSearchParams();
  const draftParam = searchParams.get('draft');

  const [step, setStep] = useState(0);
  const [jurisdictions, setJurisdictions] = useState<Jurisdiction[]>([]);
  const [draftAppId, setDraftAppId] = useState<number | null>(null);
  const [draftCode, setDraftCode] = useState<string | null>(null);
  const [draftLoading, setDraftLoading] = useState(false);
  const [clientSubmissionUuid] = useState<string>(() => createUuid());

  // Step 1
  const [applicantName, setApplicantName] = useState(user?.full_name || '');
  const [applicantType, setApplicantType] = useState('Individual Landowner');
  const [mobile, setMobile] = useState(user?.mobile || '');
  const [email, setEmail] = useState(user?.email || '');
  const [address, setAddress] = useState(user?.address || 'Padmanabhapuram, Kanniyakumari');
  const [institutionName, setInstitutionName] = useState('');
  const [departmentName, setDepartmentName] = useState('');

  // Step 2
  const [district, setDistrict] = useState('Kanniyakumari');
  const [taluk, setTaluk] = useState('Kalkulam');
  const [village, setVillage] = useState('Padmanabhapuram');
  const [surveyNumber, setSurveyNumber] = useState('');
  const [subdivisionNumber, setSubdivisionNumber] = useState('1');
  const [landClassification, setLandClassification] = useState('Patta Land');
  const [ownershipDetails, setOwnershipDetails] = useState('');

  // Step 3
  const [trees, setTrees] = useState<TreeDraft[]>([
    {
      species: 'Cocos nucifera (Coconut)',
      local_name: 'Thennai',
      count: 1,
      approximate_age_years: 20,
      condition: 'Leaning / Structural Hazard',
      reason_for_removal: 'Poses safety risk to residential structure',
      additional_explanation: '',
    },
  ]);

  // Step 4
  const [latitude, setLatitude] = useState(8.2512);
  const [longitude, setLongitude] = useState(77.3264);

  // Step 5
  const [treePhotos, setTreePhotos] = useState<File[]>([]);
  const [ownershipDoc, setOwnershipDoc] = useState<File | null>(null);
  const [supportingDoc, setSupportingDoc] = useState<File | null>(null);
  const [uploadedPhotos, setUploadedPhotos] = useState<{id: number; original_filename: string}[]>([]);
  const [uploadedDocs, setUploadedDocs] = useState<{id: number; doc_type: string; original_filename: string}[]>([]);

  // Step 6
  const [declaration, setDeclaration] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [draftMsg, setDraftMsg] = useState('');
  const [error, setError] = useState('');
  const [receipt, setReceipt] = useState<{
    application_code: string;
    current_stage: string;
    competent_authority_role: string;
    ai_outputs: string[];
  } | null>(null);

  useEffect(() => {
    if (!user || draftParam) return;
    setApplicantName((prev) => prev || user.full_name || '');
    setMobile((prev) => prev || user.mobile || '');
    setEmail((prev) => prev || user.email || '');
    setAddress((prev) => prev || user.address || 'Padmanabhapuram, Kanniyakumari');
  }, [user, draftParam]);

  useEffect(() => {
    api
      .get<Jurisdiction[]>('/api/gis/jurisdictions')
      .then((res) => setJurisdictions(res.data))
      .catch(() => {
        setError('Unable to load Kanniyakumari taluk/village list; default fallback options remain selectable.');
      });
  }, []);

  useEffect(() => {
    if (!draftParam) return;
    const idNum = Number(draftParam);
    if (!Number.isFinite(idNum) || idNum <= 0) return;

    let active = true;
    setDraftLoading(true);
    setError('');
    api
      .get(`/api/applications/${idNum}`)
      .then((res) => {
        if (!active) return;
        const d = res.data;
        setDraftAppId(d.id);
        setDraftCode(d.application_code);
        if (d.applicant_detail) {
          setApplicantName(d.applicant_detail.applicant_name || '');
          setApplicantType(d.applicant_detail.applicant_type || 'Individual Landowner');
          setMobile(d.applicant_detail.mobile || '');
          setEmail(d.applicant_detail.email || '');
          setAddress(d.applicant_detail.address || '');
          setInstitutionName(d.applicant_detail.institution_name || '');
          setDepartmentName(d.applicant_detail.department_name || '');
        }
        if (d.land_detail) {
          setDistrict(d.land_detail.district || 'Kanniyakumari');
          setTaluk(d.land_detail.taluk || 'Kalkulam');
          setVillage(d.land_detail.village || 'Padmanabhapuram');
          setSurveyNumber(d.land_detail.survey_number || '');
          setSubdivisionNumber(d.land_detail.subdivision_number || '');
          setLandClassification(d.land_detail.land_classification || 'Patta Land');
          setOwnershipDetails(d.land_detail.ownership_details || '');
        }
        if (Array.isArray(d.trees) && d.trees.length > 0) {
          setTrees(
            d.trees.map((t: TreeDraft) => ({
              species: t.species,
              local_name: t.local_name || '',
              count: t.count,
              approximate_age_years: t.approximate_age_years ?? 15,
              condition: t.condition,
              reason_for_removal: t.reason_for_removal,
              additional_explanation: t.additional_explanation || '',
            }))
          );
        }
        if (typeof d.latitude === 'number') setLatitude(d.latitude);
        if (typeof d.longitude === 'number') setLongitude(d.longitude);
        setDeclaration(Boolean(d.declaration_accepted));
        setUploadedPhotos(d.tree_photos || []);
        setUploadedDocs(d.documents || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, 'Unable to load saved draft application.'));
      })
      .finally(() => {
        if (active) setDraftLoading(false);
      });

    return () => {
      active = false;
    };
  }, [draftParam]);

  const taluks = Array.from(new Set(jurisdictions.map((j) => j.taluk)));
  const villagesForTaluk = jurisdictions.filter((j) => j.taluk === taluk);

  const validateCurrentStep = (): boolean => {
    setError('');
    if (step === 0) {
      if (!applicantName.trim() || !mobile.trim() || !email.trim() || !address.trim()) {
        setError('Please complete all required applicant contact fields.');
        return false;
      }
    }
    if (step === 1) {
      if (!surveyNumber.trim() || !ownershipDetails.trim()) {
        setError('Survey number and ownership details are required.');
        return false;
      }
    }
    if (step === 2) {
      if (trees.length === 0 || trees.some((t) => !t.species.trim() || t.count < 1 || !t.reason_for_removal.trim())) {
        setError('Please specify valid tree species, positive count, and reason for removal.');
        return false;
      }
    }
    return true;
  };

  const handleNext = () => {
    if (validateCurrentStep()) setStep((s) => Math.min(STEPS.length - 1, s + 1));
  };

  const buildPayload = (saveAsDraft: boolean) => ({
    mode: 'LIVE',
    save_as_draft: saveAsDraft,
    client_submission_uuid: clientSubmissionUuid,
    applicant_name: applicantName,
    applicant_type: applicantType,
    mobile,
    email,
    address,
    institution_name: institutionName || null,
    department_name: departmentName || null,
    district,
    taluk,
    village,
    survey_number: surveyNumber.trim() || 'PENDING',
    subdivision_number: subdivisionNumber || null,
    land_classification: landClassification,
    ownership_details: ownershipDetails.trim() || 'Draft ownership details pending completion',
    latitude,
    longitude,
    declaration_accepted: saveAsDraft ? declaration : true,
    trees,
  });

  const uploadPendingFiles = async (appId: number): Promise<string[]> => {
    const aiOutputs: string[] = [];
    for (const photo of treePhotos) {
      const fd = new FormData();
      fd.append('file', photo);
      const pRes = await api.post(`/api/applications/${appId}/photos`, fd);
      const ai = pRes.data.ai_assessment;
      setUploadedPhotos((prev) => [...prev, {id: pRes.data.id, original_filename: photo.name}]);
      if (ai) {
        aiOutputs.push(`${photo.name}: Species ${ai.predicted_species} · Risk ${ai.preliminary_risk_category}`);
      }
    }
    if (treePhotos.length > 0) setTreePhotos([]);

    if (ownershipDoc) {
      const fd = new FormData();
      fd.append('doc_type', 'LAND_OWNERSHIP');
      fd.append('file', ownershipDoc);
      const dRes = await api.post(`/api/applications/${appId}/documents`, fd);
      setUploadedDocs((prev) => [
        ...prev,
        {id: dRes.data.id, doc_type: 'LAND_OWNERSHIP', original_filename: ownershipDoc.name},
      ]);
      setOwnershipDoc(null);
    }

    if (supportingDoc) {
      const fd = new FormData();
      fd.append('doc_type', 'SUPPORTING_RECORD');
      fd.append('file', supportingDoc);
      const dRes = await api.post(`/api/applications/${appId}/documents`, fd);
      setUploadedDocs((prev) => [
        ...prev,
        {id: dRes.data.id, doc_type: 'SUPPORTING_RECORD', original_filename: supportingDoc.name},
      ]);
      setSupportingDoc(null);
    }
    return aiOutputs;
  };

  const handleSaveDraft = async () => {
    setError('');
    setDraftMsg('');
    if (!applicantName.trim() || !mobile.trim() || !email.trim() || !address.trim()) {
      setError('Applicant name, mobile, email, and address are required before saving a draft.');
      return;
    }
    setSavingDraft(true);
    try {
      const res = draftAppId
        ? await api.put(`/api/applications/${draftAppId}`, buildPayload(true))
        : await api.post('/api/applications', buildPayload(true));
      const savedId = res.data.id;
      setDraftAppId(savedId);
      setDraftCode(res.data.application_code);
      await uploadPendingFiles(savedId);
      setDraftMsg(`Draft ${res.data.application_code} saved securely.`);
    } catch (err) {
      setError(extractApiError(err, 'Unable to save draft application.'));
    } finally {
      setSavingDraft(false);
    }
  };

  const handleSubmit = async () => {
    setError('');
    setDraftMsg('');
    if (!surveyNumber.trim() || !ownershipDetails.trim()) {
      setError('Survey number and ownership details are required before submission.');
      setStep(1);
      return;
    }
    if (!declaration) {
      setError('You must accept the statutory declaration to submit.');
      return;
    }
    setSubmitting(true);
    try {
      const res = draftAppId
        ? await api.put(`/api/applications/${draftAppId}`, buildPayload(false))
        : await api.post('/api/applications', buildPayload(false));

      const appId = res.data.id;
      const aiOutputs = await uploadPendingFiles(appId);

      setReceipt({
        application_code: res.data.application_code,
        current_stage: res.data.current_stage,
        competent_authority_role: res.data.competent_authority_role,
        ai_outputs: aiOutputs,
      });
    } catch (err) {
      setError(extractApiError(err, 'Submission failed. Check all fields.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (receipt) {
    return (
      <div className="mx-auto max-w-2xl tg-surface-card p-8 space-y-5">
        <div className="flex items-center gap-3 text-[#14532D]">
          <CheckCircle2 className="h-8 w-8 shrink-0" />
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              Application Registered
            </p>
            <h1 className="font-mono text-2xl font-bold text-[#112217]">{receipt.application_code}</h1>
          </div>
        </div>
        <p className="text-sm text-[#465B4C]">
          Routed automatically to <strong>{receipt.current_stage.replace(/_/g, ' ')}</strong>. Configured competent
          authority: <strong>{receipt.competent_authority_role.replace(/_/g, ' ')}</strong>.
        </p>
        {receipt.ai_outputs.length > 0 && (
          <div className="rounded-lg bg-[#F5F7F4] p-4 text-xs space-y-1">
            <p className="font-semibold text-[#112217]">Uploaded Photo Pre-Assessment</p>
            {receipt.ai_outputs.map((line, i) => (
              <p key={i} className="font-mono">{line}</p>
            ))}
          </div>
        )}
        <div className="flex flex-wrap gap-3">
          <Link to="/citizen/dashboard" className="tg-btn-primary">Return to Dashboard</Link>
          <Link to={`/track?code=${encodeURIComponent(receipt.application_code)}`} className="tg-btn-secondary">
            Track Application
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">
            {draftCode ? `Editing Draft ${draftCode}` : 'New Tree-Cutting Permission Application'}
          </h1>
          <p className="text-sm text-[#465B4C]">
            Complete all 6 verification stages or save your progress as a draft.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSaveDraft}
          disabled={savingDraft || submitting || draftLoading}
          className="tg-btn-secondary text-xs"
        >
          <Save className="h-3.5 w-3.5" />
          {savingDraft ? 'Saving Draft...' : 'Save as Draft'}
        </button>
      </div>

      {/* Stepper */}
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-2">
        {STEPS.map((label, idx) => (
          <button
            key={label}
            type="button"
            onClick={() => {
              if (idx <= step) {
                setError('');
                setStep(idx);
              }
            }}
            className={`rounded-lg border px-2.5 py-2 text-left text-xs font-semibold transition-colors ${
              idx === step
                ? 'border-[#14532D] bg-[#14532D] text-white'
                : idx < step
                  ? 'border-[#14532D]/30 bg-white text-[#14532D]'
                  : 'border-[#D9E2D9] bg-[#F5F7F4] text-[#465B4C]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {draftLoading && (
        <div className="tg-surface-card px-4 py-3 text-xs text-[#465B4C]">Loading saved draft...</div>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
          {error}
        </div>
      )}

      {draftMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900 flex flex-wrap items-center justify-between gap-2">
          <span>{draftMsg}</span>
          <Link to="/citizen/dashboard" className="font-bold underline">View in Dashboard</Link>
        </div>
      )}

      <div className="tg-surface-card p-6 space-y-5">
        {step === 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Applicant Name *</label>
              <input value={applicantName} onChange={(e) => setApplicantName(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Applicant Type *</label>
              <select value={applicantType} onChange={(e) => setApplicantType(e.target.value)} className="tg-input">
                <option>Individual Landowner</option>
                <option>Institution / School / Trust</option>
                <option>Government Department</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Mobile *</label>
              <input value={mobile} onChange={(e) => setMobile(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Email *</label>
              <input value={email} onChange={(e) => setEmail(e.target.value)} className="tg-input" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Address *</label>
              <input value={address} onChange={(e) => setAddress(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Institution Name (optional)</label>
              <input value={institutionName} onChange={(e) => setInstitutionName(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Department Name (optional)</label>
              <input value={departmentName} onChange={(e) => setDepartmentName(e.target.value)} className="tg-input" />
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">District</label>
              <input value={district} onChange={(e) => setDistrict(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Taluk *</label>
              <select
                value={taluk}
                onChange={(e) => {
                  setTaluk(e.target.value);
                  const firstV = jurisdictions.find((j) => j.taluk === e.target.value);
                  if (firstV) setVillage(firstV.village);
                }}
                className="tg-input"
              >
                {(taluks.length ? taluks : ['Kalkulam', 'Thiruvattar', 'Vilavancode', 'Killiyoor', 'Agastheeswaram']).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Village *</label>
              <select value={village} onChange={(e) => setVillage(e.target.value)} className="tg-input">
                {(villagesForTaluk.length ? villagesForTaluk.map((v) => v.village) : [village]).map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Land Classification *</label>
              <select value={landClassification} onChange={(e) => setLandClassification(e.target.value)} className="tg-input">
                <option>Patta Land</option>
                <option>Government Poramboke</option>
                <option>Institutional Land</option>
                <option>Road / Canal Margin</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Survey Number *</label>
              <input value={surveyNumber} onChange={(e) => setSurveyNumber(e.target.value)} placeholder="e.g. 214/3A" className="tg-input font-mono" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Subdivision Number</label>
              <input value={subdivisionNumber} onChange={(e) => setSubdivisionNumber(e.target.value)} className="tg-input font-mono" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Ownership / Patta Details *</label>
              <textarea rows={3} value={ownershipDetails} onChange={(e) => setOwnershipDetails(e.target.value)} placeholder="Patta number, registered owner name, or revenue lease reference..." className="tg-input" />
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4 text-sm">
            {trees.map((t, idx) => (
              <div key={idx} className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-xs text-[#14532D]">Tree Group #{idx + 1}</span>
                  {trees.length > 1 && (
                    <button type="button" onClick={() => setTrees((prev) => prev.filter((_, i) => i !== idx))} className="text-red-700 text-xs inline-flex items-center gap-1 font-semibold">
                      <Trash2 className="h-3.5 w-3.5" /> Remove
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Species *</label>
                    <select
                      value={t.species}
                      onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, species: e.target.value} : row)))}
                      className="tg-input text-xs"
                    >
                      <option>Cocos nucifera (Coconut)</option>
                      <option>Tectona grandis (Teak)</option>
                      <option>Artocarpus heterophyllus (Jackfruit)</option>
                      <option>Mangifera indica (Mango)</option>
                      <option>Swietenia mahagoni (Mahogany)</option>
                      <option>Dalbergia latifolia (Rosewood)</option>
                      <option>Azadirachta indica (Neem)</option>
                      <option>Other Native / Exotic</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Local Name</label>
                    <input value={t.local_name} onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, local_name: e.target.value} : row)))} className="tg-input text-xs" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Number of Trees *</label>
                    <input type="number" min={1} value={t.count} onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, count: Number(e.target.value)} : row)))} className="tg-input text-xs font-mono" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Approx Age (years)</label>
                    <input type="number" min={0} value={t.approximate_age_years} onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, approximate_age_years: Number(e.target.value)} : row)))} className="tg-input text-xs font-mono" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Tree Condition *</label>
                    <input value={t.condition} onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, condition: e.target.value} : row)))} className="tg-input text-xs" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Reason for Removal *</label>
                    <input value={t.reason_for_removal} onChange={(e) => setTrees((prev) => prev.map((row, i) => (i === idx ? {...row, reason_for_removal: e.target.value} : row)))} className="tg-input text-xs" />
                  </div>
                </div>
              </div>
            ))}
            <button
              type="button"
              onClick={() =>
                setTrees((prev) => [
                  ...prev,
                  {species: 'Mangifera indica (Mango)', local_name: 'Maa', count: 1, approximate_age_years: 15, condition: 'Healthy', reason_for_removal: 'Building clearance', additional_explanation: ''},
                ])
              }
              className="tg-btn-secondary text-xs"
            >
              <Plus className="h-3.5 w-3.5" /> Add Another Species
            </button>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#374B3C] mb-1">GPS Latitude *</label>
                <input type="number" step="0.000001" value={latitude} onChange={(e) => setLatitude(Number(e.target.value))} className="tg-input font-mono" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#374B3C] mb-1">GPS Longitude *</label>
                <input type="number" step="0.000001" value={longitude} onChange={(e) => setLongitude(Number(e.target.value))} className="tg-input font-mono" />
              </div>
            </div>
            <GisTreeMap
              pickerMode
              heightClass="h-[360px]"
              selectedCoords={{lat: latitude, lng: longitude}}
              onSelectCoords={(lat, lng) => {
                setLatitude(lat);
                setLongitude(lng);
              }}
            />
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4 text-sm">
            {(uploadedPhotos.length > 0 || uploadedDocs.length > 0) && (
              <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] p-3 text-xs space-y-1">
                <p className="font-bold text-[#14532D]">Already Attached</p>
                {uploadedPhotos.map((p) => (
                  <p key={`up-${p.id}`}>Photo: {p.original_filename}</p>
                ))}
                {uploadedDocs.map((d) => (
                  <p key={`ud-${d.id}`}>{d.doc_type}: {d.original_filename}</p>
                ))}
              </div>
            )}
            <div className="rounded-lg border border-dashed border-[#C9D6C9] bg-[#F5F7F4]/60 p-4 space-y-1.5">
              <label className="block text-xs font-semibold text-[#112217]">
                Tree &amp; Geotagged Photographs (JPEG/PNG/WEBP)
              </label>
              <input
                type="file"
                multiple
                accept="image/*"
                onChange={(e) => setTreePhotos(Array.from(e.target.files || []))}
                className="text-xs"
              />
              {treePhotos.length > 0 && (
                <p className="text-xs font-semibold text-[#14532D]">{treePhotos.length} photo(s) selected.</p>
              )}
            </div>
            <div className="rounded-lg border border-dashed border-[#C9D6C9] bg-[#F5F7F4]/60 p-4 space-y-1.5">
              <label className="block text-xs font-semibold text-[#112217]">Land Ownership / Patta Document (PDF/Image)</label>
              <input type="file" accept=".pdf,image/*" onChange={(e) => setOwnershipDoc(e.target.files?.[0] || null)} className="text-xs" />
            </div>
            <div className="rounded-lg border border-dashed border-[#C9D6C9] bg-[#F5F7F4]/60 p-4 space-y-1.5">
              <label className="block text-xs font-semibold text-[#112217]">Supporting Document (Site Plan / Building Approval)</label>
              <input type="file" accept=".pdf,image/*" onChange={(e) => setSupportingDoc(e.target.files?.[0] || null)} className="text-xs" />
            </div>
          </div>
        )}

        {step === 5 && (
          <div className="space-y-4 text-sm">
            <h2 className="font-display text-base font-bold text-[#112217]">Application Summary</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-lg bg-[#F5F7F4] p-4 text-xs">
              <p><strong>Applicant:</strong> {applicantName} ({applicantType})</p>
              <p><strong>Contact:</strong> {mobile} · {email}</p>
              <p><strong>Land:</strong> {village}, {taluk} · Survey {surveyNumber} ({landClassification})</p>
              <p><strong>GPS:</strong> <span className="font-mono">{latitude}, {longitude}</span></p>
              <p className="sm:col-span-2">
                <strong>Trees:</strong> {trees.map((t) => `${t.count}x ${t.species}`).join('; ')}
              </p>
            </div>
            <label className="flex items-start gap-2.5 text-xs text-[#374B3C]">
              <input type="checkbox" checked={declaration} onChange={(e) => setDeclaration(e.target.checked)} className="mt-0.5" />
              <span>
                I declare that the land ownership, survey numbers, tree count, and coordinates provided are true, and I
                will not fell any tree prior to formal statutory approval and will complete required compensatory
                plantation.
              </span>
            </label>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-[#D9E2D9] pt-4">
          <button
            type="button"
            disabled={step === 0}
            onClick={() => {
              setError('');
              setStep((s) => Math.max(0, s - 1));
            }}
            className="tg-btn-secondary disabled:opacity-40"
          >
            Previous
          </button>

          {step < STEPS.length - 1 ? (
            <button type="button" onClick={handleNext} className="tg-btn-primary px-6">
              Next Step
            </button>
          ) : (
            <button type="button" disabled={submitting} onClick={handleSubmit} className="tg-btn-primary px-6">
              {submitting ? 'Submitting...' : 'Submit Permission Application'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
