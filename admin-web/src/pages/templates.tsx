import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, ExternalLink, Lock } from 'lucide-react'
import { api, BASE } from '../api'
import { Badge, Button, Card, ErrorBox, PageHeader } from '../ui'

type Swatch = { header: string; header_text: string; bg: string; card: string; accent: string; layout?: 'sidebar' }
type Template = { id: string; name: string; description: string; swatch: Swatch; default: boolean }

/** Small drawing of a template from its colours, so all ten can be compared at a glance. */
function Thumb({ s }: { s: Swatch }) {
  const side = s.layout === 'sidebar'
  const bar = (w: string, c: string, o = 1) => <div style={{ width: w, height: 5, borderRadius: 3, background: c, opacity: o }} />
  return (
    <div aria-hidden className="flex h-28 overflow-hidden rounded-lg border border-gray-200" style={{ background: s.bg, flexDirection: side ? 'row' : 'column' }}>
      <div className="flex shrink-0 flex-col gap-1.5 p-2.5" style={{ background: s.header, width: side ? '32%' : undefined }}>
        {bar('60%', s.header_text)}{bar('40%', s.header_text, 0.6)}
        <div className="mt-1 flex gap-1" style={{ flexDirection: side ? 'column' : 'row' }}>{bar('22%', s.header_text, 0.8)}{bar('22%', s.header_text, 0.5)}</div>
      </div>
      <div className="grid flex-1 grid-cols-2 gap-1.5 p-2">
        {[0, 1].map((i) => (
          <div key={i} className="flex flex-col gap-1 rounded p-1.5" style={{ background: s.card, border: '1px solid rgba(0,0,0,.06)' }}>
            {bar('70%', s.accent)}{bar('90%', '#9ca3af', 0.5)}{bar('60%', '#9ca3af', 0.5)}
          </div>
        ))}
      </div>
    </div>
  )
}

export function WebsiteDesign() {
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ['me'], queryFn: () => api.get('/api/v1/pharmacies/me') })
  const list = useQuery({ queryKey: ['site-templates'], queryFn: () => api.get<Template[]>('/api/v1/public/site-templates') })
  const [preview, setPreview] = useState<string | null>(null)
  const current: string = me.data?.site_template ?? 'classic'
  useEffect(() => { if (me.data && preview === null) setPreview(current) }, [me.data, current, preview])
  const save = useMutation({
    mutationFn: (id: string) => api.put('/api/v1/pharmacies/me/theme', id === 'classic' ? null : { template: id }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me'] }),
  })
  if (!me.data || !list.data) return <ErrorBox error={me.error || list.error} />
  const premium: boolean = !!me.data.plan?.features?.custom_theme
  const slug: string = me.data.slug
  const shown = list.data.find((t) => t.id === preview) ?? list.data[0]
  const src = `${BASE}/${slug}?preview=${shown.id}`
  return (
    <div className="max-w-6xl space-y-6">
      <PageHeader title="Website design"
        subtitle="Pick how your public pharmacy website looks. The licence, pharmacist and stock details are the same in every design." />
      {!premium && (
        <p className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <Lock size={16} aria-hidden />Your website uses the Classic Green design. You can preview all ten here; choosing one needs the Premium plan.
          <Link to="/billing?plan=premium" className="font-semibold underline">See Premium</Link>
        </p>
      )}
      <ErrorBox error={save.error} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {list.data.map((t) => {
          const isCurrent = t.id === current
          return (
            <section key={t.id} className={`flex flex-col rounded-xl border bg-white p-3 ${preview === t.id ? 'border-brand ring-2 ring-brand/20' : 'border-gray-200'}`}>
              <button type="button" onClick={() => setPreview(t.id)} className="text-left" aria-label={`Preview ${t.name}`}><Thumb s={t.swatch} /></button>
              <div className="mt-2 flex items-center justify-between gap-1">
                <h2 className="text-sm font-bold">{t.name}</h2>
                {isCurrent && <Badge tone="green">In use</Badge>}
              </div>
              <p className="mt-1 flex-1 text-xs text-gray-600">{t.description}</p>
              <div className="mt-3 flex gap-1.5">
                <Button variant="secondary" className="flex-1 !px-2 text-xs" onClick={() => setPreview(t.id)}>Preview</Button>
                <Button className="flex-1 !px-2 text-xs" disabled={isCurrent || save.isPending || (!premium && !t.default)}
                  onClick={() => save.mutate(t.id)}>{isCurrent ? <span className="inline-flex items-center gap-1"><Check size={14} />Chosen</span> : 'Use this'}</Button>
              </div>
            </section>
          )
        })}
      </div>
      <Card title={`Preview: ${shown.name}`} actions={
        <a href={src} target="_blank" rel="noopener" className="inline-flex items-center gap-1 text-sm font-medium text-accent">Open in new tab <ExternalLink size={14} aria-hidden /></a>}>
        <p className="mb-3 text-sm text-gray-600">This is your own website with your real details, shown in the {shown.name} design. Visitors keep seeing your current design until you press “Use this”.</p>
        <iframe key={shown.id} src={src} title={`Preview of the ${shown.name} design`} className="h-[640px] w-full rounded-lg border border-gray-200 bg-white" />
      </Card>
    </div>
  )
}
