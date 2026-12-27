import { type ReactNode } from 'react'
import { Alert, Button, Group, Loader, Text } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiGet, apiSend, errorMessage } from '../api/client'
import { usePermissions } from '../auth/usePermissions'
import { RejectInvoicePrintButton } from './RejectInvoicePrintButton'

type PrintStatus = {
  status: 'not_requested' | 'pending' | 'approved' | 'auto_approved' | 'rejected'
  reject_reason?: string | null
  can_print: boolean; remaining_seconds: number | null
}

export function InvoicePrintAccess({ invoiceId, page = false, children, exitPermit = false }: {
  invoiceId: number; page?: boolean; children?: ReactNode; exitPermit?: boolean
}) {
  const qc = useQueryClient()
  const { can } = usePermissions()
  const key = ['invoice-print-status', invoiceId]
  const status = useQuery({
    queryKey: key, queryFn: () => apiGet<PrintStatus>(`/invoice/${invoiceId}/print-status`),
    enabled: Number.isSafeInteger(invoiceId) && invoiceId > 0,
    refetchInterval: 5000,
  })
  const request = useMutation({
    mutationFn: () => apiSend<PrintStatus>(`/invoice/${invoiceId}/print-request`, 'POST'),
    onSuccess: async data => {
      qc.setQueryData(key, data)
      await qc.invalidateQueries({ queryKey: ['invoice-print-inbox'] })
    },
  })
  const approve = useMutation({
    mutationFn: () => apiSend<PrintStatus>(`/invoice/${invoiceId}/approve-print`, 'POST'),
    onSuccess: async data => {
      qc.setQueryData(key, data)
      await qc.invalidateQueries({ queryKey: ['invoice-print-inbox'] })
    },
  })
  if (status.isPending) return <Loader size="sm" />
  if (status.isError) return <Alert color="red">{errorMessage(status.error, 'دریافت وضعیت مجوز چاپ ناموفق بود.')}</Alert>
  if (status.data.status === 'rejected') return <Alert color="red" dir="rtl">
    مجوز چاپ توسط بخش مالی رد شده است؛ چاپ خودکار نیز مجاز نیست.
    {status.data.reject_reason && <Text size="sm">دلیل: {status.data.reject_reason}</Text>}
  </Alert>
  if (status.data.can_print) {
    if (page) return <>{children}</>
    return <Group gap="sm"><Button color={status.data.status === 'auto_approved' ? 'orange.5' : 'red'}
      title={status.data.status === 'auto_approved' ? 'تأیید خودکار پس از پایان مهلت' : 'تأیید توسط امور مالی'}
      onClick={() => window.open(`/invoice/${invoiceId}/print`, '_blank', 'noopener,noreferrer')}>چاپ صورتحساب</Button>
      {exitPermit && <Button color="green" variant="light" onClick={() => window.open(`/invoice/${invoiceId}/exit-permit/print`, '_blank', 'noopener,noreferrer')}>چاپ مجوز خروج</Button>}</Group>
  }
  return <Group gap="sm" align="center" dir="rtl" p={page ? 'xl' : 0}>
    {status.data.status === 'pending' ? <>
    <Alert color="yellow" py={8} px="sm">
      <Text size="xs">در انتظار تأیید بخش مالی؛ تأیید خودکار تا {Math.ceil((status.data.remaining_seconds ?? 0) / 60)} دقیقهٔ دیگر.</Text>
    </Alert>
    {can('invoice.approve_print') && <Button color="teal" variant="light" size="sm" style={{ flexShrink: 0 }} loading={approve.isPending}
      onClick={() => approve.mutate()}>تأیید مجوز چاپ</Button>}
    {can('invoice.approve_print') && <RejectInvoicePrintButton invoiceId={invoiceId} disabled={approve.isPending} />}
    </> : <Group>
      <Button onClick={() => request.mutate()} loading={request.isPending}>درخواست مجوز چاپ از بخش مالی</Button>
      {page && <Text size="sm">برای نمایش نسخهٔ قابل چاپ، ابتدا مجوز چاپ دریافت کنید.</Text>}
    </Group>}
    {request.error && <Alert color="red">{errorMessage(request.error, 'ثبت درخواست چاپ ناموفق بود.')}</Alert>}
    {approve.error && <Alert color="red">{errorMessage(approve.error, 'تأیید مجوز چاپ ناموفق بود.')}</Alert>}
  </Group>
}
