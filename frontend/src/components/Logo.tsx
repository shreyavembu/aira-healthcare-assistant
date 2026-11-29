export default function Logo({ size = 'md' }: { size?: 'md' | 'lg' }) {
  return (
    <div className="flex items-baseline gap-2">
      <span className={size === 'lg' ? 'text-3xl font-medium tracking-tight text-slate-900' : 'text-xl font-medium tracking-tight text-slate-900'}>aira</span>
      <span className="h-1.5 w-1.5 rounded-full bg-brand-500" aria-hidden />
    </div>
  )
}
