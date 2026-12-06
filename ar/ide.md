# بيئة التطوير والتحليل الثابت

الأصناف `Cairo\` مضمَّنة في الملف التنفيذي، لذلك لا تستطيع بيئة التطوير المتكاملة (IDE) العثور عليها بنفسها. يحتوي `stubs/cairo.php` على واجهة البرمجة العامة كاملة (التواقيع وتعليقات docblock، بلا أجسام الدوال)، ويُوزَّع بوصفه حزمة Composer باسم
[cairophp/stubs](https://github.com/cairophp/stubs)، وهي نسخة مطابقة لمجلد `stubs/` تُنشر مع كل إصدار. إلى أن تتوفر الحزمة على Packagist، أضف المستودع ثم اطلب الحزمة بوصفها اعتمادًا للتطوير (require-dev):

```json
{
    "repositories": [{"type": "vcs", "url": "https://github.com/cairophp/stubs"}],
    "require-dev": {"cairophp/stubs": "^0.13"}
}
```

يفهرس PhpStorm و Intelephense الحزمة من `vendor/`. أما في PHPStan فضمّن الملف
`vendor/cairophp/stubs/phpstan.neon` (تفعل phpstan/extension-installer
ذلك عنك). وفي Psalm أدرج `vendor/cairophp/stubs/cairo.php` تحت
`<stubs>`. ليس للحزمة مدخل تحميل تلقائي (autoload) عن قصد: لا تستخدم `require` مع
ملفات stubs أبدًا، لأن Cairo يعرّف هذه الأصناف بنفسه.

يعيد `make stubs` توليد الملف من ملفات PHP الخاصة ببيئة التشغيل، ويفشل اختبار
عندما يصبح الملف قديمًا.
