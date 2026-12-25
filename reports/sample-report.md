# تقرير انحراف مكوّن — icon-button (عينة مصطنعة)

> تصنيف استدلالي بسطور النص بعد تطبيع التنسيق، لا بمعنى الكود؛ القصد والإصلاح لا يُثبتان آليًا. لا دمج تلقائي.

## الأساس

- المصدر: `explicit` — الثقة: `high`
- الأساس مُعطى صراحة من المستخدم.

## ابدأ من هنا

- تغيير أصل فائت: 1 (سطر 12) — راجعها أولًا؛ قد تكون إصلاح وصولية أو أمن.
- تعارض دمج يدوي: 1 (سطر 11) — راجعها أولًا؛ قد تكون إصلاح وصولية أو أمن.
- وصولية A11Y001 سطر 5: زر أيقونة بلا اسم وصولي (aria-label/aria-labelledby).
- وصولية A11Y002 سطر 12: outline-none بلا بديل تركيز مرئي في تعبير className نفسه.

## الخلاصة

- `conflict`: 1
- `intentional_local`: 1
- `missed_upstream`: 1

## التغييرات المصنفة

### `intentional_local` — أسطر الأساس 10–10
تغيّر محلي فقط — يُرجَّح أنه مقصود، ولا يثبت القصد؛ يؤكده مالك الكود.

الأساس:
```tsx
        "bg-zinc-900 text-white",
```

المحلي:
```tsx
        "bg-emerald-700 text-white",
```

### `conflict` — أسطر الأساس 11–11
غيّر الطرفان الأسطر نفسها بصورة مختلفة — دمج يدوي لازم، لا أتمتة.

الأساس:
```tsx
        "px-4 py-2",
```

المحلي:
```tsx
        "px-5 py-2",
```

الأصل:
```tsx
        "px-3 py-1.5",
```

### `missed_upstream` — أسطر الأساس 12–12
تغيّر الأصل وبقي المحلي كالأساس — تغيير فائت؛ قد يكون إصلاحًا أو ميزة أو كسرًا، يراجَع يدويًا.

الأساس:
```tsx
        "outline-none",
```

الأصل:
```tsx
        "outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
```

## ملاحظات الوصولية (النسخة المحلية)

- `A11Y001` سطر 5: زر أيقونة بلا اسم وصولي (aria-label/aria-labelledby). الإصلاح المقترح: أضف aria-label بصياغة بشرية تصف الفعل، لا نصًا مولّدًا.
- `A11Y002` سطر 12: outline-none بلا بديل تركيز مرئي في تعبير className نفسه. الإصلاح المقترح: أضف focus-visible:ring-2 (أو ما يعادلها في نظام المشروع).

## رقعة مقترحة (للمراجعة، لا تُطبق آليًا)

```diff
--- local (before)
+++ local (proposed, review required)
@@ -2,14 +2,14 @@
 // It only mimics the copy-paste component model: a project owns this file.
 export function IconButton({ onDelete }: { onDelete: () => void }) {
   return (
-    <button
+    <button aria-label="TODO: describe this action"
       type="button"
       onClick={onDelete}
       className={[
         "inline-flex items-center justify-center rounded-md",
         "bg-emerald-700 text-white",
         "px-5 py-2",
-        "outline-none",
+        "outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
       ].join(" ")}
     >
       <TrashIcon />
```
