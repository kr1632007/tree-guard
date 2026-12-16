export interface Application {
  id: number;
  application_code: string;
  mode: 'LIVE' | 'DEMO';
  status: 'DRAFT' | 'UNDER_REVIEW' | 'CLARIFICATION_REQUIRED' | 'APPROVED' | 'REJECTED';
  current_stage: string;
  taluk: string;
  village: string;
  survey_number: string;
  land_classification: string;
  total_trees: number;
  species: string;
  applicant_name: string;
  submitted_at: string;
}

export interface PlantationRecord {
  id: number;
  application_code: string;
  required_saplings: number;
  planted_count: number;
  species_planted: string;
  compliance_status: string;
  verified_survival_rate_pct: number | null;
}
