import { useState } from 'react'
import { Button, Group, Stack, Text, TextInput } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiSend, errorMessage } from '../api/client'

export function ForkliftDriverNote({ tallyId }: { tallyId: number }) {
  type Note = { name: string | null }
  const key = ['forklift-driver', tallyId]
  const path = `/tally-header/${tallyId}/forklift-driver`
  const qc = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: () => apiGet<Note>(path) })
  const [draft, setDraft] = useState<string | null>(null)
  const value = draft ?? query.data?.name ?? ''
  const save = useMutation({
    mutationFn: (name: string) => apiSend<Note>(path, 'PUT', { name }),
    onSuccess: async (data) => {
      qc.setQueryData(key, data)
      setDraft(null)
      await qc.invalidateQueries({ queryKey: ['tally-handoff', tallyId] })
    },
  })
  return <Stack gap={4} style={{ width: 340, maxWidth: '100%' }}>
    <Group align="end" gap="xs" wrap="nowrap">
      <TextInput label="نام رانندهٔ لیفتراک" placeholder="اختیاری" maxLength={200}
        value={value} onChange={(e) => setDraft(e.currentTarget.value)}
        disabled={!query.data || save.isPending} style={{ flex: 1 }} />
      <Button size="xs" variant="light" loading={save.isPending}
        disabled={!query.data || value === (query.data.name ?? '')}
        onClick={() => save.mutate(value)}>ذخیره</Button>
    </Group>
    {query.error && <Text size="xs" c="red">{errorMessage(query.error, 'دریافت نام راننده ناموفق بود.')}</Text>}
    {save.error && <Text size="xs" c="red">{errorMessage(save.error, 'ذخیره نام راننده ناموفق بود.')}</Text>}
    {save.isSuccess && draft === null && <Text size="xs" c="teal">ذخیره شد.</Text>}
  </Stack>
}
