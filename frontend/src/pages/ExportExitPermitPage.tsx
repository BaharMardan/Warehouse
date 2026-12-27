import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useParams } from 'react-router-dom'
import { apiGet } from '../api/client'
import { CompanyLogo } from '../components/CompanyLogo'
import { InvoicePrintAccess } from '../components/InvoicePrintAccess'
import { IconPrint } from '../components/icons'
import { IranianPlate } from '../components/IranianPlate'
import { SavedInvoice, jalali, quantity } from './invoiceTypes'
import './ExportExitPermitPage.css'

const text = (value: unknown) => value == null || value === '' ? '—' : String(value)

export function ExportExitPermitPage() {
  const { id } = useParams()
  return <InvoicePrintAccess invoiceId={Number(id)} page><PermitContent invoiceId={Number(id)} /></InvoicePrintAccess>
}

function PermitContent({ invoiceId }: { invoiceId: number }) {
  const query = useQuery({ queryKey: ['invoice-print', invoiceId], queryFn: () => apiGet<SavedInvoice>(`/invoice/${invoiceId}/print-data`) })
  if (query.isPending) return <p dir="rtl">در حال بارگذاری مجوز خروج…</p>
  if (query.isError || !query.data?.export) return <p dir="rtl">مجوز خروج صادرات یافت نشد.</p>
  const data = query.data
  const e = data.export!.record
  const [iranianPlate, foreignPlate] = (e.plate || '').split('|')
  const compact = (data.header.buyer_name?.length ?? 0) > 90 || (e.kotazh?.length ?? 0) > 45
    || (e.vehicle_type?.length ?? 0) > 50 || (e.plate?.length ?? 0) > 65
  return <main className="export-permit-page" dir="rtl">
    <button className="export-permit-print" onClick={() => window.print()}><IconPrint size={30} /> چاپ مجوز خروج</button>
    <article className="export-permit-sheet">
      {[0, 1].map(copy => <section className={`export-permit-copy${compact ? ' export-permit-compact' : ''}`} key={copy}>
        <header className="export-permit-heading"><div className="export-permit-title"><CompanyLogo /><h1>مجوز خروج</h1></div>
          <div><strong>گمرک شهرک صنعتی توس</strong><strong>{text(data.header.seller_name)}</strong></div><CompanyLogo />
        </header>
        <div className="export-permit-fields">
          <PermitField label="صاحب کالا">{text(data.header.buyer_name)}</PermitField>
          <PermitField label="تاریخ"><bdi dir="ltr">{jalali(e.record_date || data.header.created_at)}</bdi></PermitField>
          <PermitField label="شماره کوتاژ"><bdi dir="ltr">{text(e.kotazh)}</bdi></PermitField>
          <PermitField label="نوع وسیلهٔ نقلیه">{text(e.vehicle_type)}</PermitField>
          <PermitField label="وزن"><bdi dir="ltr">{quantity(e.declared_weight)}</bdi><span>کیلوگرم</span></PermitField>
          <PermitField label="خدمات">صادرات</PermitField>
          <PermitField label="شماره پلاک" className="export-permit-plate-cell"><span className="export-permit-plates">
            {iranianPlate && <IranianPlate value={iranianPlate} size="print" />}
            {foreignPlate && <span className="export-permit-foreign-plate"><bdi dir="auto">{foreignPlate}</bdi></span>}
            {!iranianPlate && !foreignPlate && '—'}
          </span></PermitField>
          <PermitField label="واحد عملیات" className="export-permit-signature"><span>محل مهر / امضا</span></PermitField>
        </div>
      </section>)}
    </article>
  </main>
}

function PermitField({ label, children, className = '' }: { label: string; children: ReactNode; className?: string }) {
  return <div className={`export-permit-field ${className}`}>
    <span className="export-permit-label">{label}</span><div className="export-permit-value">{children}</div>
  </div>
}
