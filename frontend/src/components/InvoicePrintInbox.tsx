import { useEffect, useRef, useState } from 'react'
import { ActionIcon, Alert, Indicator, Button, Drawer, Group, Paper, Stack, Text, Tooltip } from '@mantine/core'
import { PrinterCheck } from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { apiGet, apiSend, errorMessage } from '../api/client'
import { usePermissions } from '../auth/usePermissions'
import { money } from './reports/reportFormat'
import { notifyWithSound } from './notificationSound'
import { RejectInvoicePrintButton } from './RejectInvoicePrintButton'

type Item = { invoice_id: number; invoice_number: number; tally_number: string | null;
  export_id?: number | null;
  requester: string; amount: number; remaining_seconds: number }

export function InvoicePrintInbox() {
  const { can, user } = usePermissions()
  const allowed = can('invoice.approve_print')
  const [opened, setOpened] = useState(false)
  const qc = useQueryClient()
  const seen = useRef<{ userId: number; ids: Set<number> } | null>(null)
  const inbox = useQuery({ queryKey: ['invoice-print-inbox', user?.id],
    queryFn: () => apiGet<{ items: Item[]; count: number }>('/invoice-print-requests'),
    enabled: allowed && !user?.must_change_password, refetchInterval: 10000,
    refetchIntervalInBackground: true,
  })
  useEffect(() => {
    if (!allowed || !user || !inbox.data) return
    const ids = inbox.data.items.map(item => item.invoice_id)
    if (seen.current?.userId !== user.id) {
      seen.current = { userId: user.id, ids: new Set(ids) }
      return // Existing requests on first load establish a silent baseline.
    }
    const fresh = ids.filter(id => !seen.current!.ids.has(id))
    fresh.forEach(id => seen.current!.ids.add(id))
    notifyWithSound(fresh.length)
  }, [allowed, user?.id, inbox.data])
  const approve = useMutation({
    mutationFn: (id: number) => apiSend(`/invoice/${id}/approve-print`, 'POST'),
    onSuccess: async () => { await Promise.all([
      qc.invalidateQueries({ queryKey: ['invoice-print-inbox'] }),
      qc.invalidateQueries({ queryKey: ['invoice-print-status'] }),
    ]) },
  })
  if (!allowed) return null
  return <>
    <Tooltip label={inbox.isError ? 'دریافت صندوق تأیید چاپ ناموفق بود' : 'صندوق تأیید چاپ صورتحساب'} withArrow>
      <Indicator label={inbox.isError ? '!' : (inbox.data?.count ?? 0).toLocaleString('en-US')} size={18}
        color={inbox.isError ? 'red' : 'orange'} disabled={!inbox.data?.count && !inbox.isError} offset={4}>
        <ActionIcon variant="light" size="lg" radius="md" aria-label="صندوق تأیید چاپ صورتحساب" onClick={() => setOpened(true)}>
          <PrinterCheck size={21} />
        </ActionIcon>
      </Indicator>
    </Tooltip>
    <Drawer opened={opened} onClose={() => setOpened(false)} position="left" size="lg" title="درخواست‌های مجوز چاپ صورتحساب" dir="rtl">
      <Stack>
        <Text size="sm" c="dimmed">پس از پایان مهلت هر درخواست، مجوز چاپ خودکار صادر می‌شود و درخواست از این فهرست کنار می‌رود.</Text>
        {inbox.isPending && <Text>در حال دریافت…</Text>}
        {inbox.error && <Alert color="red">{errorMessage(inbox.error, 'دریافت صندوق ناموفق بود.')}</Alert>}
        {approve.error && <Alert color="red">{errorMessage(approve.error, 'تأیید ناموفق بود.')}</Alert>}
        {inbox.data?.count === 0 && <Text>درخواست در انتظار تأییدی وجود ندارد.</Text>}
        {inbox.data?.items.map(item => <Paper key={item.invoice_id} withBorder p="md">
          <Stack gap="xs">
            <Text fw={700}>صورتحساب {item.invoice_number} — {item.export_id ? `صادرات ${item.export_id}` : `تالی ${item.tally_number ?? '—'}`}</Text>
            <Text size="sm">درخواست‌کننده: {item.requester} — مبلغ قابل پرداخت: {money(item.amount)} ریال</Text>
            <Text size="sm">مهلت باقی‌مانده: {Math.ceil(item.remaining_seconds / 60)} دقیقه</Text>
            <Group>
              {can('invoice.view') && <Button component={Link} to={`/invoice/${item.invoice_id}`} variant="light" onClick={() => setOpened(false)}>مشاهدهٔ صورتحساب</Button>}
              <Button color="teal" disabled={approve.isPending} onClick={() => approve.mutate(item.invoice_id)}>تأیید مجوز چاپ</Button>
              <RejectInvoicePrintButton invoiceId={item.invoice_id} disabled={approve.isPending} />
            </Group>
          </Stack>
        </Paper>)}
        {(inbox.data?.count ?? 0) > 200 && <Text size="sm">۲۰۰ درخواست اول نمایش داده می‌شود؛ پس از تأیید، موارد بعدی ظاهر می‌شوند.</Text>}
      </Stack>
    </Drawer>
  </>
}
