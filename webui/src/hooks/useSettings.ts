import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  getBuiltinInstructions,
  getSettings,
  listLanguages,
  listModels,
  saveSettings,
  testConnection,
} from '@/api/settings'
import type { SettingsInput } from '@/api/types'
import { languagesKey, modelsKey, settingsKey } from './keys'

export function useSettings() {
  return useQuery({ queryKey: settingsKey(), queryFn: getSettings })
}

export function useSaveSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: SettingsInput) => saveSettings(body),
    onSuccess: (settings) => {
      queryClient.setQueryData(settingsKey(), settings)
      // The provider may have changed, so the model catalogue is no longer valid.
      queryClient.invalidateQueries({ queryKey: modelsKey() })
    },
  })
}

export function useTestConnection() {
  return useMutation({ mutationFn: testConnection })
}

/** Populates the model pickers. Fails loudly when the provider is unreachable. */
export function useModels(enabled = true) {
  return useQuery({
    queryKey: modelsKey(),
    queryFn: listModels,
    enabled,
    retry: false,
    staleTime: 10 * 60 * 1000,
  })
}

export function useLanguages() {
  return useQuery({
    queryKey: languagesKey(),
    queryFn: listLanguages,
    staleTime: Infinity,
  })
}

/** The built-in translation instructions, for "Reset to built-in". */
export function useBuiltinInstructions() {
  return useQuery({
    queryKey: ['translation-instructions'],
    queryFn: getBuiltinInstructions,
    select: (data) => data.builtin,
    staleTime: Infinity,
  })
}
