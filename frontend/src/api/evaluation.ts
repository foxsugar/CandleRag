import { request } from './client'

export interface EvaluationCase {
  id: string
  dataset_id: string
  question: string
  reference?: string | null
  source: string
  created_at: string
}

export interface EvaluationDataset {
  id: string
  name: string
  description?: string | null
  kb_id?: string | null
  case_count: number
  created_at: string
}

export interface EvaluationDatasetDetail extends EvaluationDataset {
  cases: EvaluationCase[]
}

export interface EvaluationResult {
  id: string
  case_id?: string | null
  question: string
  answer?: string | null
  contexts?: string[] | null
  reference?: string | null
  faithfulness?: number | null
  answer_relevancy?: number | null
  context_precision?: number | null
  context_recall?: number | null
  answer_correctness?: number | null
  error?: string | null
}

export interface EvaluationRun {
  id: string
  dataset_id?: string | null
  kb_id?: string | null
  model: string
  source: string
  status: string
  error_message?: string | null
  metrics_summary?: Record<string, number> | null
  sample_size: number
  created_at: string
  finished_at?: string | null
  results?: EvaluationResult[]
}

export const evaluationApi = {
  // 测试集
  listDatasets() {
    return request<EvaluationDataset[]>('/evaluation/datasets')
  },
  getDataset(id: string) {
    return request<EvaluationDatasetDetail>(`/evaluation/datasets/${id}`)
  },
  createDataset(data: { name: string; description?: string; kb_id?: string }) {
    return request<EvaluationDataset>('/evaluation/datasets', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },
  deleteDataset(id: string) {
    return request<{ message: string }>(`/evaluation/datasets/${id}`, { method: 'DELETE' })
  },
  addCases(datasetId: string, cases: { question: string; reference?: string }[]) {
    return request<EvaluationCase[]>(`/evaluation/datasets/${datasetId}/cases`, {
      method: 'POST',
      body: JSON.stringify(cases),
    })
  },
  deleteCase(datasetId: string, caseId: string) {
    return request<{ message: string }>(`/evaluation/datasets/${datasetId}/cases/${caseId}`, {
      method: 'DELETE',
    })
  },
  generateCases(datasetId: string, data: { num_cases: number; sample: number }) {
    return request<EvaluationDatasetDetail>(`/evaluation/datasets/${datasetId}/generate`, {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  // 运行
  createRun(data: {
    kb_id?: string
    dataset_id?: string
    model?: string
    source: string
    sample_size?: number
    temperature?: number
    k?: number
  }) {
    return request<EvaluationRun>('/evaluation/runs', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },
  listRuns() {
    return request<EvaluationRun[]>('/evaluation/runs')
  },
  getRun(id: string) {
    return request<EvaluationRun>(`/evaluation/runs/${id}`)
  },
  exportRunUrl(id: string) {
    const token = localStorage.getItem('rag_access_token')
    return `/api/v1/evaluation/runs/${id}/export${token ? `?token=${token}` : ''}`
  },
}
