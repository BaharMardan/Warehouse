import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Group, Loader, Paper, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { toGregorian, toJalaali } from 'jalaali-js'
import { apiGet, errorMessage } from '../api/client'
import { JalaliDate } from '../components/JalaliDate'
import { normalizeSearchDigits } from '../utils/normalizeSearchDigits'
import { jalali, money, quantity } from './invoiceTypes'
import type { ExportRecord } from './ExportsPage'
import { PlateInput } from '../components/PlateInput'
import { IranianPlate } from '../components/IranianPlate'

type Filters = { start: string; end: string; date_basis: string; owner: string; plate: string; kotazh: string;
  driver_name: string; driver_mobile: string; declared_weight: string; scale_weight: string; invoice_number: string; state: string }
type Result = { items: ExportRecord[]; totals: { count: number; invoices: number; declared_weight: string; scale_weight: string; income: string };
  income: Record<'day' | 'month' | 'year', { period: string; count: number; total: string }[]> }
const csvHeaders = ['صاحب کالا', 'شماره پلاک', 'نام راننده', 'موبایل راننده', 'شماره کوتاژ', 'وزن اظهار (kg)', 'وزن باسکول (kg)', 'تاریخ ثبت کالا', 'شماره صورتحساب', 'تاریخ صورتحساب', 'مبلغ (ریال)']
export function ExportsReport() {
  const today = useQuery({ queryKey: ['exports-today'], queryFn: () => apiGet<{ today: string }>('/exports/today'), staleTime: 0 })
  const [filters, setFilters] = useState<Filters>({ start: '', end: '', date_basis: 'invoice', owner: '', plate: '', kotazh: '', driver_name: '', driver_mobile: '', declared_weight: '', scale_weight: '', invoice_number: '', state: 'all' })
  const [applied, setApplied] = useState<Filters | null>(null)
  const [period, setPeriod] = useState<'day' | 'month' | 'year'>('day')
  useEffect(() => { if (today.data) setFilters(old => ({ ...old, start: old.start || today.data.today, end: old.end || today.data.today })) }, [today.data])
  const report = useQuery({ queryKey: ['exports-report', applied], queryFn: () => {
    const params = new URLSearchParams(Object.entries(applied!).filter(([, value]) => value !== ''))
    return apiGet<Result>(`/exports/reports/data?${params}`)
  }, enabled: applied != null })
  const set = (key: keyof Filters, value: string) => setFilters(old => ({ ...old, [key]: normalizeSearchDigits(value).replace(/٫/g, '.') }))
  function quickRange(kind: 'day' | 'month' | 'year') {
    if (!today.data) return
    const end = today.data.today
    const [y, m, d] = end.split('-').map(Number)
    const j = toJalaali(y, m, d)
    const g = toGregorian(j.jy, kind === 'year' ? 1 : j.jm, 1)
    const start = kind === 'day' ? end : `${g.gy}-${String(g.gm).padStart(2, '0')}-${String(g.gd).padStart(2, '0')}`
    const next = { ...filters, start, end }
    setFilters(next); setApplied(next)
  }
  function download() {
    if (!report.data) return
    const cell = (v: unknown) => { const s = String(v ?? ''); return `"${(/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""')}"` }
    const rows = report.data.items.map(r => [r.owner_name, r.plate, r.driver_name, r.driver_mobile, r.kotazh, r.declared_weight, r.scale_weight, jalali(r.record_date), r.invoice_number, jalali(r.invoice_date), r.total])
    const blob = new Blob(['\ufeff' + [csvHeaders, ...rows].map(r => r.map(cell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = 'exports-report.csv'; link.click(); URL.revokeObjectURL(url)
  }
  return <Stack>
    <Paper withBorder p="md"><Stack><Title order={4}>گزارش مستقل صادرات</Title>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
        <JalaliDate label="از تاریخ" value={filters.start} onChange={v => set('start', v || '')} />
        <JalaliDate label="تا تاریخ" value={filters.end} onChange={v => set('end', v || '')} />
        <Select label="مبنای بازه تاریخ" value={filters.date_basis} onChange={v => set('date_basis', v || 'invoice')} data={[{ value: 'invoice', label: 'تاریخ صدور صورتحساب (درآمد)' }, { value: 'record', label: 'تاریخ ثبت کالای صادراتی' }]} />
        <Select label="وضعیت" value={filters.state} onChange={v => set('state', v || 'all')} data={[{ value: 'all', label: 'همه' }, { value: 'issued', label: 'دارای صورتحساب فعال' }, { value: 'draft', label: 'بدون صورتحساب فعال' }]} />
        {([['owner', 'نام صاحب کالا'], ['kotazh', 'شماره کوتاژ'], ['driver_name', 'نام راننده'], ['driver_mobile', 'موبایل راننده'], ['invoice_number', 'شماره صورتحساب']] as const).map(([key, label]) =>
          <TextInput key={key} label={label} value={filters[key]} onChange={e => set(key, e.currentTarget.value)} />)}
        {([['declared_weight', 'وزن اظهار (kg)'], ['scale_weight', 'وزن باسکول (kg)']] as const).map(([key, label]) =>
          <TextInput key={key} label={label} inputMode="decimal" value={filters[key]} onChange={e => set(key, e.currentTarget.value)} />)}
      </SimpleGrid>
      <div className="exports-plate-field exports-report-plate"><PlateInput label="شماره پلاک" value={filters.plate} onChange={v => set('plate', v)} /></div>
      <Group><Button color="green" disabled={!filters.start || !filters.end || filters.end < filters.start} onClick={() => setApplied({ ...filters })}>نمایش گزارش</Button>
        <Button variant="light" color="green" onClick={() => quickRange('day')}>امروز</Button><Button variant="light" color="green" onClick={() => quickRange('month')}>ماه جاری</Button><Button variant="light" color="green" onClick={() => quickRange('year')}>سال جاری</Button></Group>
      <Text size="xs" c="dimmed">درآمد فقط صورتحساب‌های فعال را شامل می‌شود؛ صورتحساب‌های باطل‌شده در جمع درآمد نیستند. برای درآمد یک دوره، مبنای «تاریخ صدور صورتحساب» را انتخاب کنید.</Text>
    </Stack></Paper>
    {report.isFetching && <Loader />}{report.isError && <Alert color="red">{errorMessage(report.error, 'دریافت گزارش ناموفق بود.')}</Alert>}
    {report.data && <>
      <SimpleGrid cols={{ base: 2, md: 5 }}>{[
        ['تعداد کالا', report.data.totals.count], ['تعداد صورتحساب', report.data.totals.invoices],
        ['وزن اظهار (kg)', quantity(report.data.totals.declared_weight)], ['وزن باسکول (kg)', quantity(report.data.totals.scale_weight)], ['درآمد (ریال)', money(report.data.totals.income)],
      ].map(([title, value]) => <Paper key={title} withBorder p="md"><Text size="sm" c="dimmed">{title}</Text><Text fw={800}>{value}</Text></Paper>)}</SimpleGrid>
      <Paper withBorder p="md"><Group justify="space-between"><Title order={4}>کالاهای صادراتی در بازه</Title><Button variant="light" color="green" onClick={download}>خروجی Excel (CSV)</Button></Group>
        <Table.ScrollContainer minWidth={1300}><Table striped><Table.Thead><Table.Tr>{csvHeaders.map(s => <Table.Th key={s}>{s}</Table.Th>)}</Table.Tr></Table.Thead>
          <Table.Tbody>{report.data.items.map(r => <Table.Tr key={r.id}><Table.Td>{r.owner_name}</Table.Td><Table.Td><IranianPlate value={r.plate} /></Table.Td><Table.Td>{r.driver_name}</Table.Td><Table.Td>{r.driver_mobile}</Table.Td><Table.Td>{r.kotazh}</Table.Td>
            <Table.Td>{quantity(r.declared_weight)}</Table.Td><Table.Td>{quantity(r.scale_weight)}</Table.Td><Table.Td>{jalali(r.record_date)}</Table.Td><Table.Td>{r.invoice_id ? <Button size="compact-xs" variant="subtle" component={Link} to={`/invoice/${r.invoice_id}`}>{r.invoice_number}</Button> : '—'}</Table.Td><Table.Td>{jalali(r.invoice_date)}</Table.Td><Table.Td>{money(r.total)}</Table.Td></Table.Tr>)}</Table.Tbody>
        </Table></Table.ScrollContainer>{!report.data.items.length && <Text c="dimmed" p="md">موردی در این بازه یافت نشد.</Text>}
      </Paper>
      <Paper withBorder p="md"><Group justify="space-between" mb="md"><Title order={4}>جمع درآمد در بازهٔ انتخاب‌شده</Title><Select value={period} onChange={v => setPeriod(v as typeof period)} data={[{ value: 'day', label: 'روزانه' }, { value: 'month', label: 'ماهانه' }, { value: 'year', label: 'سالانه' }]} /></Group>
        <Table><Table.Thead><Table.Tr><Table.Th>دوره (شمسی)</Table.Th><Table.Th>تعداد صورتحساب</Table.Th><Table.Th>درآمد (ریال)</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>{report.data.income[period].map(p => <Table.Tr key={p.period}><Table.Td>{p.period}</Table.Td><Table.Td>{p.count}</Table.Td><Table.Td>{money(p.total)}</Table.Td></Table.Tr>)}</Table.Tbody>
        </Table>
      </Paper>
    </>}
  </Stack>
}
