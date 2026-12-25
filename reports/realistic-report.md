# تقرير انحراف مكوّن — button (عينة واقعية)

> تصنيف استدلالي بسطور النص بعد تطبيع التنسيق، لا بمعنى الكود؛ القصد والإصلاح لا يُثبتان آليًا. لا دمج تلقائي.

## الأساس

- المصدر: `explicit` — الثقة: `high`
- الأساس مُعطى صراحة من المستخدم.

## ابدأ من هنا

- تغيير أصل فائت: 2 (سطر 10، سطر 84) — راجعها أولًا؛ قد تكون إصلاح وصولية أو أمن.
- تعارض دمج يدوي: 1 (سطر 26) — راجعها أولًا؛ قد تكون إصلاح وصولية أو أمن.
- وصولية A11Y002 سطر 10: outline-none بلا بديل تركيز مرئي في تعبير className نفسه.

## الخلاصة

- `conflict`: 1
- `intentional_local`: 2
- `missed_upstream`: 2

## التغييرات المصنفة

### `intentional_local` — أسطر الأساس 9–9
تغيّر محلي فقط — يُرجَّح أنه مقصود، ولا يثبت القصد؛ يؤكده مالك الكود.

الأساس:
```tsx
  "rounded-md text-sm font-medium transition-colors",
```

المحلي:
```tsx
  'transition-colors font-medium text-sm rounded-full'
```

### `missed_upstream` — أسطر الأساس 10–10
تغيّر الأصل وبقي المحلي كالأساس — تغيير فائت؛ قد يكون إصلاحًا أو ميزة أو كسرًا، يراجَع يدويًا.

الأساس:
```tsx
  "outline-none",
```

الأصل:
```tsx
  "outline-none focus-visible:ring-2 focus-visible:ring-zinc-950 focus-visible:ring-offset-2",
```

### `intentional_local` — أسطر الأساس 16–16
تغيّر محلي فقط — يُرجَّح أنه مقصود، ولا يثبت القصد؛ يؤكده مالك الكود.

الأساس:
```tsx
  default: "bg-zinc-900 text-zinc-50 shadow hover:bg-zinc-900/90",
```

المحلي:
```tsx
  default: 'hover:bg-emerald-700/90 shadow text-white bg-emerald-700'
```

### `conflict` — أسطر الأساس 26–26
غيّر الطرفان الأسطر نفسها بصورة مختلفة — دمج يدوي لازم، لا أتمتة.

الأساس:
```tsx
  default: "h-9 px-4 py-2",
```

المحلي:
```tsx
  default: 'py-2 px-5 h-9'
```

الأصل:
```tsx
  default: "h-9 px-3 py-2",
```

### `missed_upstream` — أسطر الأساس 84–83
تغيّر الأصل وبقي المحلي كالأساس — تغيير فائت؛ قد يكون إصلاحًا أو ميزة أو كسرًا، يراجَع يدويًا.

الأصل:
```tsx
        data-slot="button"
```

## ملاحظات الوصولية (النسخة المحلية)

- `A11Y002` سطر 10: outline-none بلا بديل تركيز مرئي في تعبير className نفسه. الإصلاح المقترح: أضف focus-visible:ring-2 (أو ما يعادلها في نظام المشروع).

## رقعة مقترحة (للمراجعة، لا تُطبق آليًا)

```diff
--- local (before)
+++ local (proposed, review required)
@@ -7,7 +7,7 @@
 const baseClasses = [
   'whitespace-nowrap gap-2 justify-center items-center inline-flex'
   'transition-colors font-medium text-sm rounded-full'
-  'outline-none'
+  'outline-none focus-visible:ring-2 focus-visible:ring-offset-2'
   'disabled:opacity-50 disabled:pointer-events-none'
   '[&_svg]:shrink-0 [&_svg]:size-4 [&_svg]:pointer-events-none'
 ].join(' ')
```
