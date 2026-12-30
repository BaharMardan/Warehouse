import { useState, type Dispatch, type SetStateAction } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Group, Modal, Paper, Radio, Select, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { Boxes, Plus } from 'lucide-react'
import { apiGet, apiSend, errorMessage } from '../api/client'
import { usePermissions } from '../auth/usePermissions'
import { useHandoff } from './TallyHandoff'
import { IranianPlate } from './IranianPlate'
import './TallyHandlingSection.css'

type Kind = 'strip' | 'stuffing' | 'crane'
type Choice = 'normal' | 'non_standard' | 'dangerous' | 'unloading' | 'loading' | null
type ServiceRow = {
  id: number
  service_kind?: Kind
  parent_service_id?: number
  is_auto_excess?: boolean
  is_auto_empty?: boolean
  number_hamel: string | null
  pricing_type: Choice
  rate_id: number | null
  code: string | null
  rate_title: string | null
  rate_code?: string | null
  number_service: number | null
  description: string | null
  calculated_amount: number | null
}
type ServiceForm = {
  choice: Choice
  rateId: number | null
  code: string | null
  quantity: string
  description: string
}
const emptyForm = (): ServiceForm => ({ choice: null, rateId: null, code: null, quantity: '', description: '' })
const fromRow = (row?: ServiceRow): ServiceForm => row ? {
  choice: row.pricing_type,
  rateId: row.rate_id,
  code: row.code ?? row.rate_code ?? null,
  quantity: row.number_service == null ? '' : String(row.number_service),
  description: row.description ?? '',
} : emptyForm()
const labels: Record<string, string> = {
  normal: 'عادی', non_standard: 'غیراستاندارد', dangerous: 'خطرناک',
  unloading: 'تخلیه', loading: 'بارگیری',
}
const digits = (value: string) => value.replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0))

export function TallyHandlingSection({ tallyId }: { tallyId: number }) {
  const qc = useQueryClient()
  const { data: handoff } = useHandoff(tallyId)
  const canEdit = usePermissions().can('tally.services') && handoff?.can_edit_services === true
  const [opened, setOpened] = useState(false)
  const [carrier, setCarrier] = useState<string | null>(null)
  const [strip, setStrip] = useState<ServiceForm>(emptyForm)
  const [stuffing, setStuffing] = useState<ServiceForm>(emptyForm)
  const [crane, setCrane] = useState<ServiceForm>(emptyForm)
  const [craneAnswer, setCraneAnswer] = useState<'yes' | 'no'>('no')
  const [transport, setTransport] = useState<string | null>(null)

  const { data: details = [], isSuccess: detailsLoaded } = useQuery({
    queryKey: ['tally-details', tallyId],
    queryFn: () => apiGet<Array<{ number_hamel: string | null; weighte: number | null; container_type: string | null }>>(`/tally/${tallyId}/details`),
  })
  const { data: stripRows = [] } = useQuery({
    queryKey: ['tally-junction', 'strip', tallyId],
    queryFn: () => apiGet<ServiceRow[]>(`/tally/${tallyId}/strip`),
  })
  const { data: stuffingRows = [] } = useQuery({
    queryKey: ['tally-junction', 'stuffing', tallyId],
    queryFn: () => apiGet<ServiceRow[]>(`/tally/${tallyId}/stuffing`),
  })
  const { data: craneRows = [] } = useQuery({
    queryKey: ['tally-junction', 'crane', tallyId],
    queryFn: () => apiGet<ServiceRow[]>(`/tally/${tallyId}/crane`),
  })
  const { data: transportationRows = [] } = useQuery({
    queryKey: ['tally-transportation', tallyId],
    queryFn: () => apiGet<Array<{ number_hamel: string; has_transportation: string }>>(`/tally/${tallyId}/transportation`),
  })
  const { data: settings = [] } = useQuery({
    queryKey: ['app-settings'],
    queryFn: () => apiGet<Array<{ key: string; value_number: string }>>('/settings'),
  })
  const { data: catalog = [] } = useQuery({
    queryKey: ['refselect', '/kala-strip', null],
    queryFn: () => apiGet<Array<{ id_kala_strip: number; code: string | null; title: string | null; normal: string | null; non_standard: string | null; dangerous: string | null }>>('/kala-strip'),
  })
  const { data: craneCatalog = [] } = useQuery({
    queryKey: ['kala_price'],
    queryFn: () => apiGet<Array<{ code: string; goods_group: string; price_unloding: number | null; price_loading: number | null }>>('/kala-price'),
  })
  const freightRate = settings.find((item) => item.key === 'freight_rate')?.value_number
  const carriers = [...new Set(details.map((row) => row.number_hamel?.trim()).filter((value): value is string => Boolean(value)))]
  const orphanedServices = detailsLoaded ? [
    ...stripRows.map(row => ({ ...row, service_kind: 'strip' as Kind })),
    ...stuffingRows.map(row => ({ ...row, service_kind: 'stuffing' as Kind })),
    ...craneRows.map(row => ({ ...row, service_kind: 'crane' as Kind })),
  ].filter(row => row.id > 0 && !row.is_auto_excess && !row.is_auto_empty
    && !carriers.includes(row.number_hamel?.trim() || '')) : []
  const removeOrphan = useMutation({
    mutationFn: (id: number) => apiSend(`/tali-kala-strip/${id}`, 'DELETE'),
    onSuccess: async () => {
      await Promise.all(['strip', 'stuffing', 'crane'].map(kind =>
        qc.invalidateQueries({ queryKey: ['tally-junction', kind, tallyId] })))
      await qc.invalidateQueries({ queryKey: ['receipt-workflow'] })
    },
  })
  const carrierOptions = carriers.map((value) => ({ value, label: value }))
  const declaredWeight = details.filter((row) => row.number_hamel === carrier).reduce((sum, row) => sum + Number(row.weighte ?? 0), 0)
  const containerSizes = details
    .filter((row) => row.number_hamel?.trim() === carrier)
    .map((row) => digits(row.container_type ?? '').trim().match(/^(?:کانتینر\s+)?(20|40)\s+فوت$/)?.[1])
    .filter((size): size is string => Boolean(size))
  const allowsSize = (size: string) => containerSizes.every((selectedSize) => selectedSize === size)
  const allowsCode = (code: string | null) => {
    if (code === '201' || code === '202' || code === '118') return allowsSize('20')
    if (code === '401' || code === '402' || code === '120') return allowsSize('40')
    return true
  }
  const sizesMatch = [strip, stuffing].every((form) => !form.choice || allowsCode(form.code)) &&
    (craneAnswer === 'no' || allowsCode(crane.code))

  const transportationFor = (number: string | null) => transportationRows.find((row) => row.number_hamel === number)?.has_transportation ?? null

  function openFor(selected: string | null) {
    setCarrier(selected)
    setStrip(fromRow(stripRows.find((row) => row.number_hamel === selected && !row.is_auto_excess && !row.is_auto_empty)))
    setStuffing(fromRow(stuffingRows.find((row) => row.number_hamel === selected && !row.is_auto_excess && !row.is_auto_empty)))
    const craneRow = craneRows.find((row) => row.number_hamel === selected && !row.is_auto_excess && !row.is_auto_empty)
    setCrane(fromRow(craneRow))
    setCraneAnswer(craneRow ? 'yes' : 'no')
    setTransport(transportationFor(selected) ?? 'no')
    setOpened(true)
  }

  async function saveService(kind: Kind, form: ServiceForm) {
    const rows = await apiGet<ServiceRow[]>(`/tally/${tallyId}/${kind}`)
    const existing = rows.find((row) => row.number_hamel === carrier && !row.is_auto_excess && !row.is_auto_empty)
    if (!form.choice) {
      if (existing) await apiSend(`/tali-kala-strip/${existing.id}`, 'DELETE')
      return
    }
    const automatic = form.choice === 'unloading' || form.choice === 'loading'
    const payload = {
      tali_id: tallyId,
      service_kind: kind,
      number_hamel: carrier,
      pricing_type: form.choice,
      kala_strip_id: automatic || kind === 'crane' ? null : form.rateId,
      code: automatic ? null : form.code,
      number_service: kind === 'crane' ? 1 : automatic ? null : form.code === '201' || form.code === '401' ? 1 : !form.quantity ? null : Number(digits(form.quantity)),
      description: form.description.trim() || null,
    }
    await apiSend(existing ? `/tali-kala-strip/${existing.id}` : '/tali-kala-strip', existing ? 'PUT' : 'POST', payload)
  }

  const save = useMutation({
    mutationFn: async () => {
      if (!sizesMatch) throw new Error('اندازه کانتینر خدمات با نوع حامل در ردیف تالی یکسان نیست. انتخاب خدمات را اصلاح کنید.')
      await saveService('strip', strip)
      await saveService('stuffing', stuffing)
      await saveService('crane', craneAnswer === 'yes' ? crane : emptyForm())
      if (transport !== transportationFor(carrier) && transport) {
        await apiSend(`/tally/${tallyId}/transportation`, 'PUT', { number_hamel: carrier, has_transportation: transport })
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tally-junction', 'strip', tallyId] })
      qc.invalidateQueries({ queryKey: ['tally-junction', 'stuffing', tallyId] })
      qc.invalidateQueries({ queryKey: ['tally-junction', 'crane', tallyId] })
      qc.invalidateQueries({ queryKey: ['tally-transportation', tallyId] })
      setOpened(false)
    },
  })

  const valid = Boolean(carrier) && Boolean(transport) && sizesMatch &&
    [strip, stuffing].every((form) => !form.choice || form.choice === 'unloading' || form.choice === 'loading' || form.rateId != null) &&
    (craneAnswer === 'no' || (crane.code === '118' || crane.code === '120'))

  function serviceBox(kind: Kind, form: ServiceForm, setForm: Dispatch<SetStateAction<ServiceForm>>) {
    const automatic = kind === 'strip' ? 'unloading' : 'loading'
    const title = kind === 'strip' ? 'استریپ یا تخلیه' : 'استافینگ یا بارگیری'
    const isAutomatic = form.choice === automatic
    const capacity = form.code === '201' ? 10000 : form.code === '401' ? 15000 : null
    const excess = capacity == null ? 0 : Math.ceil(Math.max(0, (declaredWeight - capacity) / 1000))
    const excessCode = form.code === '201' ? '202' : form.code === '401' ? '402' : null
    const excessTitle = catalog.find((row) => row.code === excessCode)?.title ?? (form.code === '201' ? 'مازاد بر ۱۰ تن کانتینر ۲۰ فوت' : 'مازاد بر ۱۵ تن کانتینر ۴۰ فوت')
    return <Paper withBorder radius="md" p="md">
      <Stack gap="sm">
        <Text fw={700}>{title}</Text>
        <Select
          label={`انتخاب ${title}`}
          placeholder="انتخاب کنید"
          data={[
            { value: 'none', label: 'شامل نمی‌شود (بدون خدمت)' },
            ...catalog.filter((row) => allowsCode(row.code)).map((row) => ({ value: String(row.id_kala_strip), label: `${row.code ?? ''} ${row.title ? `(${row.title})` : ''}`.trim(), disabled: row.code === '202' || row.code === '402' })),
            { value: automatic, label: labels[automatic] },
          ]}
          value={!form.choice ? 'none' : isAutomatic ? automatic : form.rateId == null || !allowsCode(form.code) ? null : String(form.rateId)}
          onChange={(value) => {
            if (value === 'none') setForm(emptyForm())
            else if (value === automatic) setForm({ ...form, choice: automatic, rateId: null, code: null, quantity: '' })
            else if (value) {
              const row = catalog.find((item) => String(item.id_kala_strip) === value)
              setForm({ ...form, choice: form.choice === 'normal' || form.choice === 'non_standard' || form.choice === 'dangerous' ? form.choice : 'normal', rateId: Number(value), code: row?.code ?? null })
            } else setForm(emptyForm())
          }}
          clearable
        />
        {form.choice && !isAutomatic && <>
          <Select
            label="نوع قیمت"
            data={[{ value: 'normal', label: labels.normal }, { value: 'non_standard', label: labels.non_standard }, { value: 'dangerous', label: labels.dangerous }]}
            value={form.choice}
            onChange={(value) => setForm({ ...form, choice: value as Choice })}
            allowDeselect={false}
          />
          {(form.code === '201' || form.code === '401')
            ? <Text size="sm" c="dimmed">تعداد کانتینر: ۱. {excess > 0 ? `${excessTitle}: ${excess.toLocaleString('en-US')} تن (${labels[form.choice ?? '']})` : 'مازاد وزن ندارد.'}</Text>
            : <TextInput label="تعداد" inputMode="numeric" value={form.quantity} onChange={(event) => setForm({ ...form, quantity: event.currentTarget.value })} />}
        </>}
        {form.choice === automatic && <Text size="sm" c="dimmed">
          {handoff?.cargo_type === 'volumetric'
            ? 'مبلغ از نرخ گروه کالا × تعداد پالتِ حامل انتخاب‌شده محاسبه می‌شود.'
            : 'مبلغ از نرخ گروه کالا × وزن اظهارِ حامل انتخاب‌شده محاسبه می‌شود.'}
        </Text>}
        {form.choice && <TextInput label="توضیحات" value={form.description} onChange={(event) => setForm({ ...form, description: event.currentTarget.value })} />}
      </Stack>
    </Paper>
  }

  function craneBox() {
    const size = crane.code === '118' ? '20' : crane.code === '120' ? '40' : null
    const excessCode = size === '20' ? '119' : '121'
    const emptyCode = size === '20' ? '122' : '123'
    const excess = size == null ? 0 : Math.ceil(Math.max(0, declaredWeight - (size === '20' ? 10000 : 15000)) / 1000)
    const main = craneCatalog.find(row => row.code === crane.code)?.price_unloding
    const extra = craneCatalog.find(row => row.code === excessCode)?.price_unloding
    const empty = craneCatalog.find(row => row.code === emptyCode)?.price_loading
    const money = (value: number | null | undefined) => value == null ? 'ثبت نشده' : `${Number(value).toLocaleString('en-US')} ریال`
    return <Paper withBorder radius="md" p="md"><Stack gap="sm">
      <Text fw={700}>آیا جابه‌جایی کانتینر با جرثقیل انجام می‌شود؟</Text>
      <Radio.Group value={craneAnswer} onChange={value => {
        if (value === 'yes' || value === 'no') {
          setCraneAnswer(value)
          if (value === 'no') setCrane(emptyForm())
        }
      }}><Group><Radio value="yes" label="بله" /><Radio value="no" label="خیر" /></Group></Radio.Group>
      {craneAnswer === 'yes' && <>
        <Select label="اندازه کانتینر" placeholder="انتخاب کنید"
          data={[{ value: '20', label: 'کانتینر ۲۰ فوت' }, { value: '40', label: 'کانتینر ۴۰ فوت' }].filter((option) => allowsSize(option.value))}
          value={size && allowsSize(size) ? size : null} onChange={value => setCrane({ ...crane, code: value === '20' ? '118' : '120',
            rateId: null, choice: 'normal', quantity: '1' })} allowDeselect={false} />
        {size && <Stack gap={4}>
          <Text size="sm">تخلیه کانتینر پُر: {money(main)}</Text>
          <Text size="sm">مازاد وزن: {excess.toLocaleString('en-US')} تن × {money(extra)}</Text>
          <Text size="sm">بارگیری کانتینر خالی: {money(empty)}</Text>
          {main != null && empty != null && (excess === 0 || extra != null) &&
            <Text size="sm" fw={700}>جمع جرثقیل: {money(Number(main) + excess * Number(extra ?? 0) + Number(empty))}</Text>}
        </Stack>}
      </>}
    </Stack></Paper>
  }

  return <Paper className="tally-detail-section tally-detail-junction-section" radius="xl" dir="rtl">
    <div className="tally-detail-section-header">
      <div className="tally-detail-section-heading">
        <span className="tally-detail-section-icon" aria-hidden><Boxes size={22} /></span>
        <div><Title order={3}>استریپ، استافینگ، جرثقیل و باربری</Title><Text>خدمات هر حامل را در یک پنجره ثبت کنید</Text></div>
      </div>
      {canEdit && <Button className="tally-detail-add-button" size="sm" leftSection={<Plus size={17} />} onClick={() => openFor(null)}>افزودن</Button>}
    </div>
    <div className="tally-detail-section-rule" />
    <Stack p="md" gap="xs">
      {orphanedServices.length > 0 && <Alert color="orange" title="خدمات مربوط به شماره حامل قبلی">
        <Text size="sm" mb="xs">این خدمات به هیچ‌یک از حامل‌های فعلی ردیف‌های کالا متصل نیستند و ممکن است مانع ثبت نهایی شوند. اگر با اصلاح شماره حامل دوباره خدمت ثبت کرده‌اید، خدمت قدیمی اضافی را حذف کنید.</Text>
        <Stack gap="xs">{orphanedServices.map(row => <Group key={row.id} justify="space-between" gap="xs">
          <Text size="sm">ردیف {row.id} — {row.pricing_type === 'unloading' || row.pricing_type === 'loading'
            ? labels[row.pricing_type] : row.service_kind === 'crane' ? 'جرثقیل' : row.service_kind === 'strip' ? 'استریپ' : 'استافینگ'} — حامل <bdi dir="ltr">{row.number_hamel || 'ثبت نشده'}</bdi></Text>
          {canEdit && <Button size="xs" color="red" variant="light"
            disabled={removeOrphan.isPending}
            loading={removeOrphan.isPending && removeOrphan.variables === row.id}
            onClick={() => {
              if (window.confirm(`فقط خدمت قدیمی ردیف ${row.id} برای حامل ${row.number_hamel || 'ثبت نشده'} حذف شود؟`)) {
                removeOrphan.mutate(row.id)
              }
            }}>حذف خدمت قدیمی</Button>}
        </Group>)}</Stack>
        {removeOrphan.isError && <Text c="red" size="sm" mt="xs">{errorMessage(removeOrphan.error, 'حذف خدمت قدیمی انجام نشد.')}</Text>}
      </Alert>}
      {carriers.length === 0 && <Text c="dimmed">ابتدا شماره حامل را در ردیف‌های کالا ثبت کنید.</Text>}
      {carriers.length > 0 && <Table.ScrollContainer minWidth={850}>
      <Table className="tally-handling-table" withTableBorder withColumnBorders>
        <Table.Thead><Table.Tr>
          <Table.Th>ردیف</Table.Th><Table.Th>شماره حامل</Table.Th><Table.Th>باربری</Table.Th>
          <Table.Th>استریپ / تخلیه</Table.Th><Table.Th>استافینگ / بارگیری</Table.Th>
          <Table.Th>جرثقیل</Table.Th><Table.Th>جزئیات مازاد</Table.Th>
          {canEdit && <Table.Th>عملیات</Table.Th>}
        </Table.Tr></Table.Thead>
        <Table.Tbody>{carriers.map((number, index) => {
        const stripRow = stripRows.find((row) => row.number_hamel === number && !row.is_auto_excess && !row.is_auto_empty)
        const stuffingRow = stuffingRows.find((row) => row.number_hamel === number && !row.is_auto_excess && !row.is_auto_empty)
        const craneRow = craneRows.find((row) => row.number_hamel === number && !row.is_auto_excess && !row.is_auto_empty)
        const excessRows = [...stripRows, ...stuffingRows, ...craneRows].filter((row) => row.number_hamel === number && row.is_auto_excess)
        return <Table.Tr key={number}>
          <Table.Td className="tally-handling-row-number">{(index + 1).toLocaleString('en-US')}</Table.Td>
          <Table.Td><IranianPlate value={number} /></Table.Td>
          <Table.Td>{transportationFor(number) === 'yes' ? 'بله' : transportationFor(number) === 'no' ? 'خیر' : 'ثبت نشده'}</Table.Td>
          <Table.Td>{stripRow?.rate_title ?? (stripRow ? labels[stripRow.pricing_type ?? ''] : '—')}</Table.Td>
          <Table.Td>{stuffingRow?.rate_title ?? (stuffingRow ? labels[stuffingRow.pricing_type ?? ''] : '—')}</Table.Td>
          <Table.Td>{craneRow ? craneRow.rate_title ?? 'کانتینر' : 'خیر'}</Table.Td>
          <Table.Td>{excessRows.length ? excessRows.map((row) => <Text key={`${row.parent_service_id}-${row.rate_code}`} size="sm" c="blue">{row.service_kind === 'strip' ? 'استریپ' : row.service_kind === 'stuffing' ? 'استافینگ' : 'جرثقیل'}: {row.rate_title}: {Number(row.number_service).toLocaleString('en-US')} تن ({labels[row.pricing_type ?? '']})</Text>) : '—'}</Table.Td>
          {canEdit && <Table.Td><Button size="xs" color="blue" variant="light" onClick={() => openFor(number)}>ویرایش خدمات</Button></Table.Td>}
        </Table.Tr>
      })}</Table.Tbody>
      </Table></Table.ScrollContainer>}
    </Stack>
    <Modal opened={opened} onClose={() => setOpened(false)} title="افزودن استریپ یا استافینگ" size="lg" centered classNames={{ content: 'tally-detail-modal', header: 'tally-detail-modal-header', body: 'tally-detail-modal-body', title: 'tally-detail-modal-title' }}>
      <div className="tally-detail-modal-form" dir="rtl">
      <Stack className="tally-detail-modal-scroll" gap="md">
        <Select label="شماره حامل" placeholder="از شماره‌حامل‌های ثبت‌شده انتخاب کنید" data={carrierOptions} value={carrier} onChange={(value) => {
          setCarrier(value)
          setStrip(fromRow(stripRows.find((row) => row.number_hamel === value && !row.is_auto_excess && !row.is_auto_empty)))
          setStuffing(fromRow(stuffingRows.find((row) => row.number_hamel === value && !row.is_auto_excess && !row.is_auto_empty)))
          const craneRow = craneRows.find((row) => row.number_hamel === value && !row.is_auto_excess && !row.is_auto_empty)
          setCrane(fromRow(craneRow))
          setCraneAnswer(craneRow ? 'yes' : 'no')
          setTransport(transportationFor(value) ?? 'no')
        }} renderOption={({ option }) => <IranianPlate value={option.value} />} searchable />
        {serviceBox('strip', strip, setStrip)}
        {serviceBox('stuffing', stuffing, setStuffing)}
        {craneBox()}
        <Paper withBorder radius="md" p="md"><Stack gap="sm"><Text fw={700}>آیا بار شامل باربری می‌شود؟</Text><Radio.Group value={transport ?? ''} onChange={setTransport}><Group><Radio value="yes" label="بله" /><Radio value="no" label="خیر" /></Group></Radio.Group>{transport === 'yes' && <Text size="sm" c="dimmed">نرخ ثابت از تنظیمات: {freightRate == null ? '—' : `${Number(freightRate).toLocaleString('en-US')} ریال`}</Text>}</Stack></Paper>
        {!sizesMatch && <Alert color="red">اندازه کانتینر خدمات با نوع حامل در ردیف تالی یکسان نیست. انتخاب خدمات را اصلاح کنید.</Alert>}
        {save.isError && <Alert color="red">{errorMessage(save.error, 'ثبت خدمات ناموفق بود.')}</Alert>}
      </Stack>
      <Group className="tally-detail-modal-actions" justify="flex-start"><Button onClick={() => save.mutate()} loading={save.isPending} disabled={!valid}>ذخیره</Button><Button variant="default" onClick={() => setOpened(false)}>لغو</Button></Group>
      </div>
    </Modal>
  </Paper>
}
