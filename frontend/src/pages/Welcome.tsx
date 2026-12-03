import { ArrowRight, HeartPulse, Stethoscope } from 'lucide-react'
import { Link } from 'react-router-dom'
import Disclaimer from '../components/Disclaimer'
import Logo from '../components/Logo'

/** Signed-out landing page: choose the patient or the doctor journey. */
export default function Welcome() {
  return (
    <div className="min-h-full bg-slate-50">
      <div className="mx-auto flex max-w-5xl flex-col px-4 py-10 sm:px-6">
        <Logo size="lg" />
        <h1 className="mt-14 max-w-2xl text-[34px] font-medium leading-tight text-slate-900">
          An AI health assistant that listens carefully, and knows when you need a doctor.
        </h1>
        <p className="mt-3 max-w-2xl text-slate-600">Choose how you want to use AIRA.</p>

        <div className="mt-10 grid gap-5 md:grid-cols-2">
          <section className="flex flex-col rounded-3xl bg-white p-7 shadow-sm ring-1 ring-slate-200/70" aria-labelledby="for-patients">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-50 text-brand-700"><HeartPulse className="h-5 w-5" /></div>
            <h2 id="for-patients" className="mt-5 text-xl font-semibold text-slate-900">I’m a Patient</h2>
            <p className="mt-2 flex-1 text-sm text-slate-600">
              Describe your symptoms by text or voice, keep your health record and reports in one place, and get careful guidance on what to do next.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to="/register" className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
                Create Patient Account <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/login" className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">Patient Sign In</Link>
            </div>
          </section>

          <section className="flex flex-col rounded-3xl bg-white p-7 shadow-sm ring-1 ring-slate-200/70" aria-labelledby="for-doctors">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-sky-50 text-sky-700"><Stethoscope className="h-5 w-5" /></div>
            <h2 id="for-doctors" className="mt-5 text-xl font-semibold text-slate-900">I’m a Doctor</h2>
            <p className="mt-2 flex-1 text-sm text-slate-600">
              Apply with your medical registration and credentials. After an AIRA administrator approves your application, review consultations that patients choose to share.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to="/for-doctors/register" className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
                Apply as a Doctor <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/for-doctors/login" className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">Doctor Sign In</Link>
            </div>
          </section>
        </div>

        <Disclaimer compact className="mt-10" />
        <p className="mt-6 text-center text-xs text-slate-500">
          Administrator? <Link to="/admin/login" className="font-medium text-slate-700 hover:underline">Sign in here</Link>
        </p>
      </div>
    </div>
  )
}
