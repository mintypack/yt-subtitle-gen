import { api } from './client'
import type { ConnectionTestResult, Language, ModelInfo, Settings, SettingsInput } from './types'

export function getSettings() {
  return api.get<Settings>('/settings')
}

export function saveSettings(body: SettingsInput) {
  return api.put<Settings>('/settings', body)
}

export function testConnection() {
  return api.post<ConnectionTestResult>('/settings/test-connection')
}

export function listModels() {
  return api.get<ModelInfo[]>('/models')
}

export function listLanguages() {
  return api.get<Language[]>('/languages')
}

export function getBuiltinInstructions() {
  return api.get<{ builtin: string }>('/translation/instructions')
}
