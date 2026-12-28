import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, Badge, Button, Group, Loader, Modal, Paper, SimpleGrid, Stack, Table, Tabs, Text, TextInput, Title } from '@mantine/core'
import { apiGet, apiSend, errorMessage } from '../api/client'
import { usePermissions } from '../auth/usePermissions'
import { BackButton } from '../components/BackButton'
import { PageHeader } from '../components/PageHeader'
import { JalaliDate } from '../components/JalaliDate'
import { createRequestId } from '../utils/requestId'
import { normalizeSearchDigits } from '../utils/normalizeSearchDigits'
import { jalali, money, quantity } from './invoiceTypes'
import { ExportsReport } from './ExportsReport'
import { PlateInput } from '../components/PlateInput'
import { IranianPlate } from '../components/IranianPlate'
import { TermValueSelect } from '../components/TermValueSelect'
import './ExportsPage.css'

export type ExportRecord = { id: number; owner_id?: number | null; owner_name: string | null; owner_national_id?: string | null;
  owner_economic_code?: string | null; owner_phone?: string | null; owner_address?: string | null; vehicle_type?: string | null; plate: string | null; driver_name: string | null;
  driver_mobile: string | null; kotazh: string | null; declared_weight: string | null; scale_weight: string | null; record_date: string | null;
  invoice_id: number | null; invoice_number: number | null; invoice_date: string | null; total: string | null }
type Draft = { owner_name: string; owner_national_id: string; owner_economic_code: string; owner_phone: string; owner_address: string; vehicle_type: string; plate: string; driver_name: string; driver_mobile: string; kotazh: string;
  declared_weight: string; scale_weight: string; record_date: string }
type Preview = { total: string; preview_hash: string; rows: { description: string; price: string; note: string }[] }
const empty = (): Draft => ({ owner_name: '', owner_national_id: '', owner_economic_code: '', owner_phone: '', owner_address: '', vehicle_type: '', plate: '', driver_name: '', driver_mobile: '', kotazh: '', declared_weight: '', scale_weight: '', record_date: '' })

export function ExportsPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [deleting, setDeleting] = useState<ExportRecord | null>(null)
  const remove = useMutation({ mutationFn: (id: number) => apiSend(`/exports/${id}`, 'DELETE'),
    onSuccess: async () => { setDeleting(null); await qc.invalidateQueries() } })
  const [tab, setTab] = useState<string | null>('list')
  const [search, setSearch] = useState('')
  const list = useQuery({ queryKey: ['exports'], queryFn: () => apiGet<ExportRecord[]>('/exports') })
  const term = normalizeSearchDigits(search).trim()
  const rows = (list.data ?? []).filter(row => [row.owner_name, row.kotazh, row.plate, row.driver_name,
    row.driver_mobile, row.declared_weight, row.scale_weight, jalali(row.record_date), row.invoice_number]
    .some(value => normalizeSearchDigits(String(value ?? '')).includes(term)))
  return <Stack dir="rtl">
    <PageHeader title="صادرات" subtitle="ثبت کالای صادراتی و صدور صورتحساب" color="green"
      actions={<Group>{can('exports.edit') && <Button component={Link} to="/exports/new" color="green">افزودن صادرات</Button>}<BackButton to="/" /></Group>} />
    <Tabs value={tab} onChange={setTab} color="green">
      <Tabs.List><Tabs.Tab value="list">لیست صادراتی‌ها</Tabs.Tab>{can('exports.reports') && <Tabs.Tab value="reports">گزارش‌گیری صادرات</Tabs.Tab>}</Tabs.List>
      <Tabs.Panel value="list" pt="md"><Stack>
        <TextInput placeholder="جستجو در صادرات…" value={search} onChange={e => setSearch(e.currentTarget.value)} />
        {list.isPending && <Loader />}{list.isError && <Alert color="red">{errorMessage(list.error, 'دریافت صادرات ناموفق بود.')}</Alert>}
        <Paper withBorder p="sm"><Table.ScrollContainer minWidth={850}><Table striped highlightOnHover>
          <Table.Thead><Table.Tr>{['ردیف', 'صاحب کالا', 'شماره پلاک', 'شماره کوتاژ', 'وزن اظهار (kg)', 'وزن باسکول (kg)', 'تاریخ', 'صورتحساب', 'عملیات'].map(s => <Table.Th key={s}>{s}</Table.Th>)}</Table.Tr></Table.Thead>
          <Table.Tbody>{rows.map((row, index) => <Table.Tr key={row.id}>
            <Table.Td>{index + 1}</Table.Td><Table.Td>{row.owner_name}</Table.Td><Table.Td><IranianPlate value={row.plate} /></Table.Td><Table.Td>{row.kotazh}</Table.Td>
            <Table.Td>{quantity(row.declared_weight)}</Table.Td><Table.Td>{quantity(row.scale_weight)}</Table.Td><Table.Td>{jalali(row.record_date)}</Table.Td>
            <Table.Td>{row.invoice_id ? <Button component={Link} to={`/invoice/${row.invoice_id}`} size="xs" variant="light" color="green">{row.invoice_number}</Button> : <Badge color="gray">ذخیره‌شده</Badge>}</Table.Td>
            <Table.Td><Group gap="xs" wrap="nowrap"><Button component={Link} to={`/exports/${row.id}`} variant="light" size="xs" color="green">مشاهده</Button>
              {can('exports.edit') && <Button component={Link} to={`/exports/${row.id}`} variant="light" size="xs" color="blue"
                disabled={!!row.invoice_id} title={row.invoice_id ? 'برای ویرایش ابتدا صورتحساب فعال را باطل کنید' : 'ویرایش کالای صادراتی'}>ویرایش</Button>}
              {can('exports.delete') && <Button color="red" variant="light" size="xs" onClick={() => { remove.reset(); setDeleting(row) }}>حذف</Button>}</Group></Table.Td>
          </Table.Tr>)}</Table.Tbody>
        </Table></Table.ScrollContainer>{!list.isPending && !rows.length && <Text ta="center" c="dimmed" p="md">موردی یافت نشد.</Text>}</Paper>
      </Stack></Tabs.Panel>
      {can('exports.reports') && <Tabs.Panel value="reports" pt="md">{tab === 'reports' && <ExportsReport />}</Tabs.Panel>}
    </Tabs>
    <Modal opened={!!deleting} onClose={() => { if (!remove.isPending) setDeleting(null) }} title="حذف کالای صادراتی" centered dir="rtl" closeOnClickOutside={!remove.isPending} closeOnEscape={!remove.isPending} withCloseButton={!remove.isPending}>
      <Stack><Text>کالای صادراتی {deleting?.id} از فهرست فعال حذف شود؟</Text>
        {deleting?.invoice_id && <Alert color="orange">صورتحساب فعال شمارهٔ {deleting.invoice_number} نیز باطل می‌شود. سوابق برای پیگیری حفظ می‌شوند.</Alert>}
        {remove.isError && <Alert color="red">{errorMessage(remove.error, 'حذف انجام نشد.')}</Alert>}
        <Group><Button color="red" loading={remove.isPending} onClick={() => deleting && remove.mutate(deleting.id)}>حذف صادرات</Button><Button variant="default" disabled={remove.isPending} onClick={() => setDeleting(null)}>انصراف</Button></Group>
      </Stack>
    </Modal>
  </Stack>
}

export function ExportFormPage() {
  const { id } = useParams()
  const isNew = !id
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { can } = usePermissions()
  const [form, setForm] = useState<Draft>(empty)
  const [requestId] = useState(createRequestId)
  const [issuingId, setIssuingId] = useState<number | null>(null)
  const record = useQuery({ queryKey: ['export', id], queryFn: () => apiGet<ExportRecord>(`/exports/${id}`), enabled: !isNew })
  const today = useQuery({ queryKey: ['exports-today'], queryFn: () => apiGet<{ today: string }>('/exports/today'), enabled: isNew, staleTime: 0 })
  useEffect(() => {
    if (record.data) { const r = record.data; setForm({ owner_name: r.owner_name || '', owner_national_id: r.owner_national_id || '',
      owner_economic_code: r.owner_economic_code || '', owner_phone: r.owner_phone || '', owner_address: r.owner_address || '', vehicle_type: r.vehicle_type || '',
      plate: r.plate || '', driver_name: r.driver_name || '', driver_mobile: r.driver_mobile || '', kotazh: r.kotazh || '',
      declared_weight: r.declared_weight ?? '', scale_weight: r.scale_weight ?? '', record_date: r.record_date?.slice(0, 10) || '' }) }
  }, [record.data])
  useEffect(() => { if (isNew && today.data) setForm(old => ({ ...old, record_date: old.record_date || today.data.today })) }, [isNew, today.data])
  const locked = !!record.data?.invoice_id || !can('exports.edit')
  const set = (key: keyof Draft, value: string | number | null) => setForm(old => ({ ...old, [key]:
    typeof value === 'string' && (key === 'declared_weight' || key === 'scale_weight')
      ? normalizeSearchDigits(value).replace(/٫/g, '.').replace(/[٬,]/g, '') : value }))
  const valid = [form.declared_weight, form.scale_weight].every(value => value === '' || Number.isFinite(Number(value)) && Number(value) >= 0)
  const save = useMutation({
    mutationFn: (issue: boolean) => apiSend<{ id: number }>(isNew ? '/exports' : `/exports/${id}`, isNew ? 'POST' : 'PUT',
      { ...form, ...(isNew ? { request_id: requestId } : {}) }).then(result => ({ ...result, issue })),
    onSuccess: async result => {
      await qc.invalidateQueries({ queryKey: ['exports'] })
      await qc.invalidateQueries({ queryKey: ['export'] })
      if (result.issue) setIssuingId(result.id)
      else navigate(`/exports/${result.id}`, { replace: true })
    },
  })
  if (!isNew && record.isPending) return <Loader />
  if (record.isError) return <Alert color="red">{errorMessage(record.error, 'دریافت کالا ناموفق بود.')}</Alert>
  return <Stack dir="rtl">
    <PageHeader title={isNew ? 'افزودن کالای صادراتی' : `کالای صادراتی ${id}`} color="green" actions={<BackButton to="/exports" />} />
    {record.data?.invoice_id && <Alert color="green">صورتحساب صادر شده است. اطلاعات این کالا تا زمان ابطال صورتحساب قابل تغییر نیست.
      <Button component={Link} to={`/invoice/${record.data.invoice_id}`} variant="light" color="green" mx="sm">مشاهده صورتحساب {record.data.invoice_number}</Button></Alert>}
    <Paper withBorder radius="lg" p="lg"><Stack>
      <Title order={4}>اطلاعات کالای صادراتی</Title>
      <Paper withBorder radius="md" p="md" className="exports-owner-box">
      <Title order={5} mb="md">مشخصات صاحب کالا</Title>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {([['owner_name','نام صاحب کالا / نام شرکت'],['owner_national_id','کد ملی / شناسه ملی'],['owner_economic_code','کد اقتصادی'],['owner_phone','تلفن'],['owner_address','آدرس']] as const).map(([key,label]) =>
          <TextInput key={key} style={key === 'owner_address' ? { gridColumn: '1 / -1' } : undefined} label={label} value={form[key]} onChange={e => set(key, e.currentTarget.value)} disabled={locked || save.isPending} />)}
      </SimpleGrid>
      </Paper>
      <Paper withBorder radius="md" p="md" className="exports-cargo-box">
      <Title order={5} mb="md">اطلاعات کالا و راننده</Title>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TermValueSelect label="نوع وسیلهٔ نقلیه" categoryId={5} value={form.vehicle_type || null} onChange={v => set('vehicle_type', v || '')} disabled={locked || save.isPending} />
        <fieldset className="exports-plate-field" disabled={locked || save.isPending} style={{ border: 0, padding: 0, margin: 0, minWidth: 0, pointerEvents: locked || save.isPending ? 'none' : undefined }}>
          <PlateInput label="شماره پلاک" value={form.plate} onChange={v => set('plate', v)} />
        </fieldset>
        <TextInput label="نام راننده" value={form.driver_name} onChange={e => set('driver_name', e.currentTarget.value)} disabled={locked || save.isPending} />
        <TextInput label="شماره موبایل راننده" value={form.driver_mobile} onChange={e => set('driver_mobile', normalizeSearchDigits(e.currentTarget.value))} disabled={locked || save.isPending} />
        <TextInput label="شماره کوتاژ" value={form.kotazh} onChange={e => set('kotazh', normalizeSearchDigits(e.currentTarget.value))} disabled={locked || save.isPending} />
        <div style={locked || save.isPending ? { pointerEvents: 'none', opacity: .6 } : undefined}>
          <JalaliDate label="تاریخ" clearable value={form.record_date} onChange={v => set('record_date', v || '')} /></div>
        <TextInput label="وزن اظهار (کیلوگرم)" inputMode="decimal" value={form.declared_weight} onChange={e => set('declared_weight', e.currentTarget.value)} disabled={locked || save.isPending} />
        <TextInput label="وزن باسکول (کیلوگرم)" inputMode="decimal" value={form.scale_weight} onChange={e => set('scale_weight', e.currentTarget.value)} disabled={locked || save.isPending} />
      </SimpleGrid>
      </Paper>
      {save.isError && <Alert color="red">{errorMessage(save.error, 'ذخیره انجام نشد.')}</Alert>}
      {!locked && <Group><Button color="green" disabled={!valid} loading={save.isPending} onClick={() => save.mutate(false)}>ذخیره</Button>
        {can('exports.issue') && <Button color="green" variant="light" disabled={!valid || save.isPending} onClick={() => save.mutate(true)}>ذخیره و صدور صورتحساب</Button>}</Group>}
      {!isNew && !record.data?.invoice_id && can('exports.issue') && locked && <Button color="green" onClick={() => setIssuingId(Number(id))}>صدور صورتحساب</Button>}
    </Stack></Paper>
    <ExportIssueModal exportId={issuingId} onClose={() => { setIssuingId(null); if (isNew) navigate('/exports') }} />
  </Stack>
}

function ExportIssueModal({ exportId, onClose }: { exportId: number | null; onClose: () => void }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [number, setNumber] = useState('')
  const [requestId, setRequestId] = useState('')
  useEffect(() => { setNumber(''); setRequestId(createRequestId()) }, [exportId])
  const preview = useQuery({ queryKey: ['export-preview', exportId], queryFn: () => apiSend<Preview>(`/exports/${exportId}/preview`, 'POST'), enabled: exportId != null, staleTime: 0 })
  const issue = useMutation({ mutationFn: () => apiSend<{ invoice_id: number }>(`/exports/${exportId}/invoice`, 'POST', {
    invoice_number: number.trim(), request_id: requestId, preview_hash: preview.data?.preview_hash,
  }), onSuccess: async result => { await qc.invalidateQueries({ queryKey: ['exports'] }); navigate(`/invoice/${result.invoice_id}`) } })
  useEffect(() => { issue.reset() }, [exportId])
  return <Modal opened={exportId != null} onClose={onClose} closeOnClickOutside={!issue.isPending} withCloseButton={!issue.isPending} closeOnEscape={!issue.isPending} title="صدور صورتحساب صادرات" centered dir="rtl" size="lg">
    <Stack>{preview.isPending && <Loader />}{preview.isError && <Alert color="red">{errorMessage(preview.error, 'محاسبه صورتحساب ناموفق بود.')}<Button onClick={() => preview.refetch()}>محاسبه مجدد</Button></Alert>}
      {preview.data && <>{preview.data.rows.map((row, i) => <Paper key={i} withBorder p="sm"><Group justify="space-between"><Text>{row.description}</Text><Text>{money(row.price)} ریال</Text></Group><Text c="dimmed" size="xs">{row.note}</Text></Paper>)}
        <Text fw={800}>جمع کل: {money(preview.data.total)} ریال</Text>
        <TextInput label="شماره صورتحساب" description="شماره صورتحساب را به‌صورت دستی وارد کنید." required value={number} onChange={e => setNumber(normalizeSearchDigits(e.currentTarget.value))} />
        <Text size="xs" c="dimmed">پس از صدور، چاپ نیازمند مجوز امور مالی یا پایان مهلت تأیید است.</Text>
        <Button color="green" loading={issue.isPending} disabled={!/^[0-9]{1,15}$/.test(number.trim()) || Number(number) <= 0} onClick={() => issue.mutate()}>صدور صورتحساب</Button></>}
      {issue.isError && <Alert color="red">{errorMessage(issue.error, 'صدور انجام نشد.')}<Button variant="subtle" onClick={() => preview.refetch()}>محاسبه مجدد</Button></Alert>}
    </Stack>
  </Modal>
}
