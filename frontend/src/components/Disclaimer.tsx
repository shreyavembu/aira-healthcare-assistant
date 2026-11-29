import clsx from 'clsx'

export default function Disclaimer({ compact, className }: { compact?: boolean; className?: string }) {
  return (
    <p className={clsx('text-slate-500', compact ? 'text-xs' : 'text-sm', className)} role="note">
      aira gives health information, not a diagnosis, and does not replace a doctor. in an emergency, call <strong className="font-medium text-slate-700">112</strong>.
    </p>
  )
}
