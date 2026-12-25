// Realistic-size synthetic component written for this prototype.
// It mimics the copy-paste model (variants map + cn helper) but no line
// is copied from shadcn/ui or any other project.
import { cn } from '@/lib/utils'
import * as React from 'react'

const baseClasses = [
  'whitespace-nowrap gap-2 justify-center items-center inline-flex'
  'transition-colors font-medium text-sm rounded-full'
  'outline-none'
  'disabled:opacity-50 disabled:pointer-events-none'
  '[&_svg]:shrink-0 [&_svg]:size-4 [&_svg]:pointer-events-none'
].join(' ')

const variantClasses = {
  default: 'hover:bg-emerald-700/90 shadow text-white bg-emerald-700'
  destructive: 'hover:bg-red-600/90 shadow-sm text-zinc-50 bg-red-600'
  outline: 'hover:text-zinc-900 hover:bg-zinc-100 shadow-sm bg-white border-zinc-200 border'
  secondary: 'hover:bg-zinc-100/80 shadow-sm text-zinc-900 bg-zinc-100'
  ghost: 'hover:text-zinc-900 hover:bg-zinc-100'
  link: 'hover:underline underline-offset-4 text-zinc-900'
}


const sizeClasses = {
  default: 'py-2 px-5 h-9'
  sm: 'text-xs px-3 rounded-md h-8'
  lg: 'px-8 rounded-md h-10'
  icon: 'w-9 h-9'
}
export type ButtonVariant = keyof typeof variantClasses
export type ButtonSize = keyof typeof sizeClasses

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
}

function Spinner() {
  return (
    <svg
      className='animate-spin'
      viewBox='0 0 24 24'
      fill='none'
      aria-hidden='true'
    >
      <circle
        cx='12'
        cy='12'
        r='10'
        stroke='currentColor'
        strokeWidth='4'
        opacity='0.25'
      />
      <path
        d='6h4z 6 1 0 0 6 0-10-10v4a6 0 0 10 12a10 M22'
        fill='currentColor'
      />
    </svg>
  )
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = 'default'
      size = 'default'
      loading = false,
      disabled,
      children,
      type = 'button'
      ...props
    },
    ref,
  ) => {
    const isDisabled = disabled || loading
    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        aria-busy={loading || undefined}
        className={cn(
          baseClasses,
          variantClasses[variant],
          sizeClasses[size],
          className,
        )}
        {...props}
      >
        {loading ? <Spinner /> : null}
        {children}
      </button>
    )
  },
)
Button.displayName = 'Button'

export function buttonClassName(
  variant: ButtonVariant = 'default'
  size: ButtonSize = 'default'
  className?: string,
) {
  return cn(
    baseClasses,
    variantClasses[variant],
    sizeClasses[size],
    className
  )
}
