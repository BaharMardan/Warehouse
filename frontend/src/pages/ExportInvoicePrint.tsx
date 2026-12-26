import { CompanyLogo } from '../components/CompanyLogo'
import { useEffect, useRef } from 'react'
import { IconPrint } from '../components/icons'
import { SavedInvoice, jalali, money } from './invoiceTypes'
import './ExportInvoicePrint.css'

const shown = (v: unknown) => v == null || v === '' ? '—' : String(v)
export function ExportInvoicePrint({ data, user }: { data: SavedInvoice; user: string }) {
  const sheetRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const reset = () => {
      sheetRef.current?.style.removeProperty('--export-print-scale')
      sheetRef.current?.style.removeProperty('--export-print-width')
    }
    const fit = () => {
      const sheet = sheetRef.current
      if (!sheet) return
      reset()
      const availableHeight = 197 * 96 / 25.4
      let scale = 1
      for (let attempt = 0; attempt < 10; attempt++) {
        const height = sheet.offsetHeight * scale
        if (height <= availableHeight) break
        scale *= (availableHeight - 2) / height
        sheet.style.setProperty('--export-print-scale', String(scale))
        sheet.style.setProperty('--export-print-width', `${285 / scale}mm`)
      }
    }
    window.addEventListener('beforeprint', fit)
    window.addEventListener('afterprint', reset)
    return () => { window.removeEventListener('beforeprint', fit); window.removeEventListener('afterprint', reset) }
  }, [])
  const h = data.header
  const e = data.export!.record
  return <main className="export-print-page" dir="rtl"><article ref={sheetRef} className="export-print-sheet">
    <header className="export-print-heading"><div className="export-print-title"><div className="export-print-title-row"><button className="export-print-action" onClick={() => window.print()} title="چاپ صورتحساب صادرات" aria-label="چاپ صورتحساب صادرات"><IconPrint size={32} /></button>
      <h1>صورتحساب صادرات <bdi dir="ltr">{h.invoice_number ?? h.id_sorat}</bdi></h1></div></div>
      <div className="export-print-brand"><CompanyLogo /><div><strong>{h.seller_name}</strong><small>کاربر: {user} — تاریخ صدور: {jalali(h.created_at)}</small></div></div></header>
    <div className="export-print-parties">
      <section><h2>مشخصات فروشنده</h2><p>{h.seller_name}</p><p>نشانی: {h.seller_address}</p><p>شناسه ملی: {h.seller_national_id}</p></section>
      <section><h2>مشخصات خریدار</h2><div className="export-print-fields">
        <span>صاحب کالا: {shown(h.buyer_name)}</span><span>شناسه ملی: {shown(h.buyer_national_id)}</span>
        <span>کد اقتصادی: {shown(h.buyer_economic_code)}</span><span>شماره تماس: {shown(h.buyer_phone)}</span>
        <span>شماره کوتاژ: <bdi dir="ltr">{e.kotazh}</bdi></span><span>شماره پلاک: <bdi dir="ltr">{e.plate}</bdi></span>
        <span>نام راننده: {e.driver_name}</span><span>موبایل راننده: <bdi dir="ltr">{e.driver_mobile}</bdi></span>
        <span>تاریخ بار: {jalali(e.record_date)}</span><span>نشانی: {shown(h.buyer_address)}</span>
      </div></section>
    </div>
    <ExportAmounts data={data} />
    <ExportSignatures representative={h.representative_name} />
    <div className="export-print-cut">نسخهٔ انتظامات — صورتحساب صادرات {h.invoice_number ?? h.id_sorat}</div>
    <ExportAmounts data={data} />
    <ExportSignatures representative={h.representative_name} />
  </article></main>
}
function ExportSignatures({ representative }: { representative: string | null }) {
  return <footer className="export-print-footer"><section><strong>تأییدکننده</strong>
    <small>توزیع نسخ الکترونیکی: ۱- صدور اسناد ۲- امور مالی</small></section>
    <section><strong>نماینده صاحب کالا</strong><span>{representative || ' '}</span></section></footer>
}
function ExportAmounts({ data }: { data: SavedInvoice }) {
  return <table className="export-print-table"><thead><tr><th>ردیف</th><th>شرح خدمات</th><th>مبلغ (ریال)</th></tr></thead>
    <tbody>{data.details.map((r, i) => <tr key={r.id_detail}><td>{i + 1}</td><td>{r.description}</td><td>{money(r.price)}</td></tr>)}</tbody>
    <tfoot><tr><th colSpan={2}>جمع کل / مبلغ قابل پرداخت</th><th>{money(data.grand_total)}</th></tr></tfoot></table>
}
