# بيئة التطوير والتحليل الثابت

الأصناف `Cairo\` مضمَّنة في الملف التنفيذي، لذلك لا تستطيع بيئة التطوير المتكاملة (IDE) العثور عليها بنفسها. يحتوي `stubs/cairo.php` على واجهة البرمجة العامة كاملةً (التواقيع وتعليقات docblock، دون أجسام الدوال)، ويُوزَّع حزمةَ Composer باسم [cairophp/stubs](https://github.com/cairophp/stubs)، وهي نسخة مطابقة لمجلد `stubs/` تُنشر مع كل إصدار. إلى أن تُتاح الحزمة على Packagist، أضِف المستودع ثم اطلبها بوصفها اعتمادًا للتطوير (require-dev):

```json
{
    "repositories": [{"type": "vcs", "url": "https://github.com/cairophp/stubs"}],
    "require-dev": {"cairophp/stubs": "^0.18"}
}
```

يفهرس PhpStorm و Intelephense الحزمة من `vendor/`. أما في PHPStan فضمِّن الملف `vendor/cairophp/stubs/phpstan.neon` (تتولى phpstan/extension-installer ذلك عنك). وفي Psalm أدرِج `vendor/cairophp/stubs/cairo.php` ضمن `<stubs>`. ليس للحزمة مدخل تحميل تلقائي (autoload) عمدًا: لا تستخدم `require` مع ملفات stubs أبدًا، لأن Cairo يعرّف هذه الأصناف بنفسه.

يُعيد `make stubs` توليد الملف من ملفات PHP الخاصة ببيئة التشغيل، ويفشل اختبارٌ عندما يصبح الملف قديمًا.

## وكلاء البرمجة

يكتب الأمر `cairo skills publish` مهاراتٍ (skills) تُعلِّم وكلاء البرمجة كيف يبنون على Cairo داخل التطبيق، في المجلدين `.agents/skills` و`.claude/skills`، مع الخيار `--laravel` أو `--symfony` لتطبيق يعمل بأحدهما: انظر [`cairo skills publish`](command-line.md#cairo-skills-publish).
