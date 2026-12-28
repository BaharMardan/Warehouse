import './RemainingInvoiceModal.css'
import { InvoiceNumberInput, validInvoiceNumber } from './InvoiceNumberInput'
import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ActionIcon, Alert, Badge, Button, Group, Loader, Modal, NumberInput, Paper, Select, SimpleGrid, Stack, Table, Text, TextInput, Tooltip } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconPlus, IconTrash } from './icons'
import { useNavigate } from 'react-router-dom'
import { apiGet, apiSend, errorMessage } from '../api/client'
import { invoiceDescription, money } from '../pages/invoiceTypes'
import { normalizeSearchDigits } from '../utils/normalizeSearchDigits'

// Normalize before NumberInput parses the change, including pasted values.
function normalizeNumberInput(event: FormEvent<HTMLInputElement>) {
  const input = event.target as HTMLInputElement
  const normalized = normalizeSearchDigits(input.value).replace(/٫/g, '.').replace(/٬/g, ',')
  if (normalized === input.value) return
  const start = input.selectionStart
  const end = input.selectionEnd
  input.value = normalized
  if (start != null && end != null) input.setSelectionRange(start, end)
}

type Goods = { id: number; row_number: number; zarib_mahal: string | null; description: string | null; hscode: string | null; kala_code: string | null; number_hamel: string | null; remaining_amount?: string | number }
type Service = { id: number; title: string; price: string | null }
type Demand = { id: number; code: string | null; title: string; price_gher_edari: string | null; price_holiday: string | null }
type Options = { other_services: Service[]; demand_services?: Demand[]; original_invoice_number?: number; original_invoice_id: number; cargo: string; goods: Goods[]; original_insurance: string }
type CargoInput = { source_id: number; hscode: string; kala_code: string; amount: string }
type CargoRow = { key: string; source: string | null; hscode: string; code: string; amount: string | number }
const emptyRow = (): CargoRow => ({ key: requestId(), source: null, hscode: '', code: '', amount: '' })
type Input = { days: number; insurance_percent: string; rows: CargoInput[]; other_services: { service_id: number; quantity: string }[];
  supplementary_services: { name: string | null; amount: string }[];
  demand_services: { service_id: number; quantity: string; pricing_type: 'off_hours' | 'holiday' }[] }
type Preview = { preview_hash: string; total: string; calc_note: string; rows: { kind: string; description: string; quantity: string | null; price: string; note: string }[] }

function requestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

export function RemainingInvoiceModal({ receiptId, close, nonCustoms = false }: { receiptId: number; close: () => void; nonCustoms?: boolean }) {
  const [invoiceNumber, setInvoiceNumber] = useState('')
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [request] = useState(requestId)
  const [days, setDays] = useState<string | number>('')
  const [percent, setPercent] = useState<string | number>(0)
  const [cargoRows, setCargoRows] = useState<CargoRow[]>(() => [emptyRow()])
  const updateRow = (key: string, change: Partial<CargoRow>) => setCargoRows(previous => previous.map(row => row.key === key ? { ...row, ...change } : row))
  const [services, setServices] = useState<{ key: string; id: string | null; quantity: string | number; customName?: string; customAmount?: string | number }[]>([])
  const [customEditor, setCustomEditor] = useState<{ key: string; name: string; amount: string | number } | null>(null)
  const [demands, setDemands] = useState<{ key: string; id: string | null; quantity: string | number; pricing_type: 'off_hours' | 'holiday' }[]>([])
  const { data, isPending, isError } = useQuery({
    queryKey: ['remaining-options', receiptId, nonCustoms],
    queryFn: () => apiGet<Options>(`/ghabz/${receiptId}/remaining-invoice${nonCustoms ? "?non_customs=true" : ""}`),
  })
  const input: Input = { days: Number(days), insurance_percent: String(percent), other_services: services.filter(row => row.id !== '__supplementary__').map(row => ({ service_id: Number(row.id), quantity: String(row.quantity) })),
    supplementary_services: services.filter(row => row.id === '__supplementary__').map(row => ({ name: row.customName?.trim() || null, amount: String(row.customAmount ?? '') })),
    demand_services: nonCustoms ? demands.map(row => ({ service_id: Number(row.id), quantity: String(row.quantity), pricing_type: row.pricing_type })) : [],
    rows: cargoRows.map(row => ({ source_id: Number(row.source), hscode: row.hscode.trim(), kala_code: row.code.trim(), amount: String(row.amount) })) }
  const key = JSON.stringify(input)
  const volumetric = data?.cargo === 'volumetric' || data?.cargo === 'yes'
  const valid = Number.isSafeInteger(Number(days)) && Number(days) > 0
    && String(percent) !== '' && Number(percent) >= 0 && Number(percent) <= 100
    && cargoRows.every(row => !!row.source && !!row.hscode.trim() && !!row.code.trim()
      && Number.isFinite(Number(row.amount)) && Number(row.amount) > 0)
    && services.every(row => row.id === '__supplementary__'
      ? String(row.customAmount ?? '').trim() !== '' && Number.isInteger(Number(row.customAmount)) && Number(row.customAmount) >= 0
      : !!row.id && Number(row.quantity) > 0 && Number.isFinite(Number(row.quantity)))
    && (!nonCustoms || demands.every(row => !!row.id && Number(row.quantity) > 0 && Number.isFinite(Number(row.quantity))))
  const [debouncedKey] = useDebouncedValue(key, 450)
  const calculate = useQuery({
    queryKey: ['remaining-preview', receiptId, nonCustoms, debouncedKey],
    queryFn: () => apiSend<Preview>(`/ghabz/${receiptId}/remaining-invoice/preview${nonCustoms ? "?non_customs=true" : ""}`, 'POST', JSON.parse(debouncedKey)),
    enabled: !!data && valid && key === debouncedKey,
    retry: false,
    staleTime: 0,
  })
  const current = valid && key === debouncedKey && !calculate.isError ? calculate.data : undefined
  const calculating = valid && (key !== debouncedKey || calculate.isFetching)
  const issue = useMutation({
    mutationFn: () => apiSend<{ invoice_id: number }>(`/ghabz/${receiptId}/remaining-invoice${nonCustoms ? "?non_customs=true" : ""}`, 'POST',
      { ...input, preview_hash: current!.preview_hash, request_id: request, invoice_number: invoiceNumber }),
    onSuccess: async result => {
      await qc.invalidateQueries({ queryKey: ['invoice-list'] })
      close()
      navigate(`/invoice/${result.invoice_id}`)
    },
  })
  const selectGoods = (key: string, value: string | null) => {
    const row = data?.goods.find(item => String(item.id) === value)
    updateRow(key, { source: value, hscode: row?.hscode ?? '', code: String(row?.kala_code ?? ''), ...(nonCustoms ? { amount: row?.remaining_amount ?? '' } : {}) })
  }
  return <><Modal trapFocus={!customEditor} classNames={{ content: 'remaining-modal', header: 'remaining-modal-header', body: 'remaining-modal-body' }} opened onClose={() => { if (!issue.isPending && !customEditor) close() }} size={900} radius="lg" padding="lg" centered dir="rtl"
    title={<Text fw={800} size="lg">صدور صورتحساب باقی‌مانده</Text>} closeOnClickOutside={!issue.isPending}
    closeOnEscape={!issue.isPending} withCloseButton={!issue.isPending}>
    <Stack gap="md">
      {isPending && <Group justify="center" py="xl"><Loader size="sm" /><Text>در حال دریافت اطلاعات…</Text></Group>}
      {isError && <Alert color="red" radius="md">دریافت اطلاعات ناموفق بود یا صورتحساب اصلی فعال وجود ندارد.</Alert>}
      {data && <>
        <Paper className="remaining-original" withBorder radius="md" p="sm">
          <Group justify="space-between" gap="xs">
            <Badge variant="light" size="lg">صورتحساب اصلی {data.original_invoice_number ?? data.original_invoice_id}</Badge>
            <Text size="sm" c="dimmed">بیمهٔ اصلی: <bdi>{money(data.original_insurance)}</bdi> ریال</Text>
          </Group>
        </Paper>
        <Paper className="remaining-cargo" withBorder radius="md" p="md">
          <Stack gap="sm">
            <Group justify="space-between">
              <Text fw={700} c="blue">اطلاعات بار باقی‌مانده</Text>
              <Button variant="light" size="xs" leftSection={<IconPlus size={16} />} disabled={issue.isPending || cargoRows.length >= 100}
                onClick={() => setCargoRows(previous => [...previous, emptyRow()])}>افزودن ردیف</Button>
            </Group>
            {cargoRows.map((row, index) => <Paper key={row.key} withBorder radius="md" p="sm"><Stack gap="sm">
              <Group justify="space-between"><Text size="sm" fw={600}>ردیف {index + 1}</Text>
                <ActionIcon color="red" variant="light" disabled={issue.isPending || cargoRows.length === 1} aria-label={`حذف ردیف ${index + 1}`}
                  onClick={() => setCargoRows(previous => previous.filter(item => item.key !== row.key))}><IconTrash size={18} /></ActionIcon>
              </Group>
            <Select classNames={{ dropdown: 'remaining-goods-dropdown', option: 'remaining-colored-option' }} label="انتخاب کالا از تالی" placeholder="کالا را انتخاب کنید" searchable required value={row.source} onChange={value => selectGoods(row.key, value)}
              radius="md" disabled={issue.isPending} data={data.goods.map(row => ({ value: String(row.id),
                label: `${row.description || 'کالا'} — HS ${row.hscode || '—'}${row.number_hamel ? ` — ${row.number_hamel}` : ''} — ردیف ${row.row_number.toLocaleString('en-US')} — ضریب محل: ${row.zarib_mahal || 'نامشخص'}` }))} />
            <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
              <TextInput label="HS Code" required radius="md" value={row.hscode} onChange={e => updateRow(row.key, { hscode: normalizeSearchDigits(e.currentTarget.value) })} disabled={issue.isPending} maxLength={100} />
              <TextInput label="کد گروه کالا" required radius="md" value={row.code} onChange={e => updateRow(row.key, { code: normalizeSearchDigits(e.currentTarget.value) })} disabled={issue.isPending} maxLength={50} />
            </SimpleGrid>
              <NumberInput onChangeCapture={normalizeNumberInput} label={volumetric ? 'تعداد پالت باقی‌مانده' : 'وزن باقی‌مانده (کیلوگرم)'} radius="md" placeholder="مقدار باقی‌مانده"
                thousandSeparator="," value={row.amount} onChange={value => updateRow(row.key, { amount: value })} min={0} decimalScale={4} required disabled={issue.isPending} />
            </Stack></Paper>)}
            <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
              <NumberInput onChangeCapture={normalizeNumberInput} label="تعداد روز" radius="md" placeholder="مثلاً ۷" value={days} onChange={setDays} min={1}
                allowDecimal={false} required disabled={issue.isPending} />
              <NumberInput onChangeCapture={normalizeNumberInput} label="درصد بیمه باقی‌مانده" radius="md" value={percent} onChange={setPercent}
                min={0} max={100} decimalScale={4} suffix=" %" required disabled={issue.isPending} />
            </SimpleGrid>
            <Text size="xs" c="dimmed">تعداد روز برای همهٔ ردیف‌ها مشترک است و بیمه یک‌بار برای کل صورتحساب محاسبه می‌شود.</Text>
          </Stack>
        </Paper>
        <Paper className="remaining-services" withBorder radius="md" p="md">
          <Stack gap="sm">
            <Group justify="space-between">
              <Group gap="xs"><Text fw={700} c="violet">سایر خدمات</Text><Badge variant="light" color="violet">اختیاری</Badge></Group>
              <Button color="violet" variant="light" size="xs" radius="md" leftSection={<IconPlus size={16} />} disabled={issue.isPending || services.length >= 100}
                onClick={() => setServices(previous => [...previous, { key: requestId(), id: null, quantity: 1 }])}>افزودن خدمت</Button>
            </Group>
            {services.length === 0 && <Text size="sm" c="dimmed"></Text>}
            {services.map((row, index) => <Group key={row.key} align="flex-end" gap="sm" wrap="nowrap">
              <Select classNames={{ dropdown: 'remaining-services-dropdown', option: 'remaining-colored-option' }} label="خدمت" placeholder="انتخاب خدمت" searchable required radius="md" style={{ flex: 1, minWidth: 0 }} value={row.id}
                disabled={issue.isPending} data={[...data.other_services.map(service => ({ value: String(service.id), label: service.title })),
                  { value: '__supplementary__', label: row.customName?.trim() ? `خدمات تکمیلی و غیر متعارف (${row.customName.trim()})` : 'خدمات تکمیلی و غیر متعارف' }]}
                onChange={id => {
                  if (id === '__supplementary__') setCustomEditor({ key: row.key, name: row.customName ?? '', amount: row.customAmount ?? '' })
                  else setServices(previous => previous.map(item => item.key === row.key ? { ...item, id } : item))
                }} />
              {row.id === '__supplementary__' ? <Stack gap={3}>
                <Text size="xs">{money(row.customAmount ?? 0)} ریال</Text>
                <Button size="xs" variant="light" color="violet" disabled={issue.isPending}
                  onClick={() => setCustomEditor({ key: row.key, name: row.customName ?? '', amount: row.customAmount ?? '' })}>ویرایش مبلغ و نام</Button>
              </Stack> : <NumberInput onChangeCapture={normalizeNumberInput} label="تعداد" required radius="md" min={0} decimalScale={4} value={row.quantity} disabled={issue.isPending} w={100}
                onChange={quantity => setServices(previous => previous.map(item => item.key === row.key ? { ...item, quantity } : item))} />}
              <Tooltip label="حذف خدمت" withArrow>
                <ActionIcon color="red" variant="light" radius="md" size={36} mb={1} style={{ flexShrink: 0 }} disabled={issue.isPending}
                  aria-label={`حذف خدمت ${index + 1}`} onClick={() => setServices(previous => previous.filter(item => item.key !== row.key))}>
                  <IconTrash size={18} />
                </ActionIcon>
              </Tooltip>
            </Group>)}
          </Stack>
        </Paper>
      </>}
      {data && nonCustoms && <Paper className="remaining-demand" withBorder radius="md" p="md">
        <Stack gap="sm">
          <Group justify="space-between">
            <Group gap="xs"><Text fw={700} c="pink">دیماند</Text><Badge variant="light" color="pink">اختیاری</Badge></Group>
            <Button size="xs" color="pink" variant="light" leftSection={<IconPlus size={16} />} disabled={issue.isPending || demands.length >= 100}
              onClick={() => setDemands(previous => [...previous, { key: requestId(), id: null, quantity: 1, pricing_type: 'off_hours' }])}>افزودن دیماند</Button>
          </Group>
          {demands.map((row, index) => <Group key={row.key} align="end" wrap="wrap" gap="sm">
            <Select label="انتخاب دیماند" placeholder="انتخاب کنید" searchable required value={row.id ? `${row.id}:${row.pricing_type}` : null}
              disabled={issue.isPending} style={{ flex: 1, minWidth: 180 }}
              classNames={{ dropdown: 'remaining-demand-dropdown', option: 'remaining-colored-option' }}
              data={(data.demand_services ?? []).flatMap(item => (['off_hours', 'holiday'] as const).map(pricing => {
                const rate = pricing === 'holiday' ? item.price_holiday : item.price_gher_edari
                const validRate = rate != null && String(rate).trim() !== '' && Number.isFinite(Number(rate)) && Number(rate) >= 0
                return { value: `${item.id}:${pricing}`, disabled: !validRate,
                  label: `${item.code ?? ''} ${item.title} — ${pricing === 'holiday' ? 'در روزهای تعطیل' : 'در ساعات غیر اداری'}: ${validRate ? `${money(rate)} ریال` : 'تعرفه ثبت نشده'}` }
              }))}
              onChange={value => {
                const [id, pricing] = (value ?? '').split(':')
                if (pricing === 'off_hours' || pricing === 'holiday') setDemands(previous => previous.map(item => item.key === row.key ? { ...item, id, pricing_type: pricing } : item))
              }} />
            <NumberInput label="تعداد" required value={row.quantity} min={0} decimalScale={4} w={100}
              onChangeCapture={normalizeNumberInput} disabled={issue.isPending}
              onChange={quantity => setDemands(previous => previous.map(item => item.key === row.key ? { ...item, quantity } : item))} />
            <Tooltip label="حذف دیماند" withArrow><ActionIcon color="red" variant="light" size={36} disabled={issue.isPending}
              aria-label={`حذف دیماند ${index + 1}`} onClick={() => setDemands(previous => previous.filter(item => item.key !== row.key))}>
              <IconTrash size={18} />
            </ActionIcon></Tooltip>
          </Group>)}
        </Stack>
      </Paper>}
      {calculate.isError && valid && key === debouncedKey && <Alert color="red" radius="md">
        {errorMessage(calculate.error, 'محاسبه انجام نشد')}
        <Button variant="subtle" size="xs" onClick={() => calculate.refetch()}>تلاش دوباره</Button>
      </Alert>}
      {current && !calculating && <Table.ScrollContainer minWidth={580}>
        <Table className="remaining-preview" striped verticalSpacing="sm"><Table.Thead><Table.Tr><Table.Th>شرح</Table.Th><Table.Th>تعداد</Table.Th><Table.Th>مبلغ (ریال)</Table.Th><Table.Th>نحوهٔ محاسبه</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>{current.rows.map((row, index) => <Table.Tr key={index}>
            <Table.Td>{invoiceDescription(row.description) || '—'}</Table.Td><Table.Td>{row.quantity ?? '—'}</Table.Td><Table.Td><bdi>{money(row.price)}</bdi></Table.Td><Table.Td><Text size="xs" c="dimmed">{row.note}</Text></Table.Td>
          </Table.Tr>)}</Table.Tbody></Table>
      </Table.ScrollContainer>}
      <InvoiceNumberInput value={invoiceNumber} onChange={setInvoiceNumber} disabled={issue.isPending} />
      {issue.isError && <Alert color="red" radius="md">{errorMessage(issue.error, 'صدور انجام نشد؛ دوباره تلاش کنید')}</Alert>}
      <Paper className="remaining-total" withBorder radius="md" p="md" aria-live="polite">
        <Group justify="space-between" mb="md">
          <div><Text fw={700}>مبلغ قابل پرداخت</Text><Text size="xs" c="dimmed"></Text></div>
          {calculating ? <Group gap="xs"><Loader size="xs" /><Text size="sm">در حال محاسبه…</Text></Group>
            : current ? <Text fw={800} size="lg" c="teal"><bdi>{money(current.total)}</bdi> ریال</Text>
            : <Text size="sm" c="dimmed">{valid ? 'مبلغ هنوز آماده نیست' : ''}</Text>}
        </Group>
        <Group justify="flex-end">
          <Button variant="default" radius="md" disabled={issue.isPending} onClick={close}>انصراف</Button>
          <Button color="teal" radius="md" loading={issue.isPending} disabled={!current || calculating || !valid || !validInvoiceNumber(invoiceNumber)}
            onClick={() => { if (current && validInvoiceNumber(invoiceNumber) && !issue.isPending) issue.mutate() }}>صدور صورتحساب باقی‌مانده</Button>
        </Group>
      </Paper>
    </Stack>
  </Modal>
  <Modal opened={customEditor !== null} onClose={() => setCustomEditor(null)} title="خدمات تکمیلی و غیر متعارف" centered dir="rtl" zIndex={400}>
    {customEditor && <Stack>
      <TextInput label="نام خدمت (اختیاری)" value={customEditor.name} maxLength={200}
        onChange={event => setCustomEditor({ ...customEditor, name: event.currentTarget.value })} />
      <NumberInput label="مبلغ (ریال)" required value={customEditor.amount} min={0} decimalScale={0}
        thousandSeparator="," onChangeCapture={normalizeNumberInput}
        onChange={amount => setCustomEditor({ ...customEditor, amount })} />
      <Group justify="flex-end">
        <Button variant="default" onClick={() => setCustomEditor(null)}>انصراف</Button>
        <Button color="violet" disabled={String(customEditor.amount).trim() === '' || !Number.isInteger(Number(customEditor.amount)) || Number(customEditor.amount) < 0}
          onClick={() => {
            setServices(previous => previous.map(row => row.key === customEditor.key
              ? { ...row, id: '__supplementary__', customName: customEditor.name.trim(), customAmount: customEditor.amount } : row))
            setCustomEditor(null)
          }}>ثبت خدمت</Button>
      </Group>
    </Stack>}
  </Modal></>
}
