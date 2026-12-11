import { useState } from 'react'
import { Alert, Button, Group, Modal, Stack, Text, Textarea } from '@mantine/core'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { apiSend, errorMessage } from '../api/client'

export function RejectInvoicePrintButton({ invoiceId, disabled = false }: { invoiceId: number; disabled?: boolean }) {
  const [opened, setOpened] = useState(false)
  const [reason, setReason] = useState('')
  const qc = useQueryClient()
  const reject = useMutation({
    mutationFn: () => apiSend(`/invoice/${invoiceId}/reject-print`, 'POST', { reason: reason.trim() }),
    onSuccess: async data => {
      qc.setQueryData(['invoice-print-status', invoiceId], data)
      setOpened(false)
      await qc.invalidateQueries({ queryKey: ['invoice-print-inbox'] })
    },
  })
  return <>
    <Button color="red" variant="light" size="sm" disabled={disabled}
      onClick={() => { setReason(''); reject.reset(); setOpened(true) }}>رد مجوز چاپ</Button>
    <Modal opened={opened} onClose={() => { if (!reject.isPending) setOpened(false) }}
      title="رد مجوز چاپ صورتحساب" dir="rtl" closeOnClickOutside={!reject.isPending}
      closeOnEscape={!reject.isPending} withCloseButton={!reject.isPending}>
      <Stack>
        <Text size="sm">پس از رد مجوز، پایان مهلت باعث تأیید خودکار نمی‌شود و چاپ این صورتحساب مسدود می‌ماند.</Text>
        <Textarea label="دلیل رد مجوز چاپ" required value={reason} maxLength={1000} autosize minRows={3}
          disabled={reject.isPending} onChange={event => setReason(event.currentTarget.value)} />
        {reject.error && <Alert color="red">{errorMessage(reject.error, 'رد مجوز چاپ ناموفق بود.')}</Alert>}
        <Group justify="flex-end">
          <Button variant="default" disabled={reject.isPending} onClick={() => setOpened(false)}>انصراف</Button>
          <Button color="red" loading={reject.isPending} disabled={!reason.trim()} onClick={() => reject.mutate()}>رد مجوز چاپ</Button>
        </Group>
      </Stack>
    </Modal>
  </>
}
