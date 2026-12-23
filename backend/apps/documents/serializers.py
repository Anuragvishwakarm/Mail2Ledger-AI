from rest_framework import serializers

from . import extraction as rules
from .models import (
    AutoImportSetting,
    Document,
    DocumentStatus,
    DocumentType,
    Extraction,
    FileKind,
    OCRResult,
    TextMethod,
)
from .services import can_retry

GMAIL_ID = r"^[A-Za-z0-9_-]{1,64}$"


class MessagePreviewQuerySerializer(serializers.Serializer):
    connection_id = serializers.UUIDField()
    message_id = serializers.RegexField(GMAIL_ID)


class AttachmentPreviewSerializer(serializers.Serializer):
    part_id = serializers.CharField()
    filename = serializers.CharField()
    mime_type = serializers.CharField()
    size = serializers.IntegerField()
    supported = serializers.BooleanField()
    reason = serializers.CharField()
    imported = serializers.BooleanField()


class BodyPreviewSerializer(serializers.Serializer):
    available = serializers.BooleanField()
    mime_type = serializers.CharField()
    imported = serializers.BooleanField()


class MessagePreviewSerializer(serializers.Serializer):
    message_id = serializers.CharField()
    sender = serializers.CharField(source="from")
    subject = serializers.CharField()
    received_at = serializers.DateTimeField(allow_null=True)
    attachments = AttachmentPreviewSerializer(many=True)
    body = BodyPreviewSerializer()


class ImportRequestSerializer(serializers.Serializer):
    connection_id = serializers.UUIDField()
    message_id = serializers.RegexField(GMAIL_ID)
    part_ids = serializers.ListField(
        child=serializers.RegexField(r"^[0-9.]{1,32}$"), max_length=20, allow_empty=True, default=list
    )
    include_body = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if not attrs["part_ids"] and not attrs["include_body"]:
            raise serializers.ValidationError("Choose at least one attachment or the email text.")
        return attrs


class ImportItemSerializer(serializers.Serializer):
    part_id = serializers.CharField()
    filename = serializers.CharField()
    result = serializers.ChoiceField(choices=["imported", "duplicate", "skipped"])
    reason = serializers.CharField()
    document_id = serializers.UUIDField(allow_null=True)


class ImportResultSerializer(serializers.Serializer):
    imported = serializers.IntegerField()
    duplicates = serializers.IntegerField()
    skipped = serializers.IntegerField()
    items = ImportItemSerializer(many=True)


class DocumentSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    document_type_label = serializers.CharField(source="get_document_type_display", read_only=True)
    kind = serializers.ChoiceField(source="source_file.kind", choices=FileKind.choices, read_only=True)
    filename = serializers.CharField(source="source_file.filename", read_only=True)
    mime_type = serializers.CharField(source="source_file.mime_type", read_only=True)
    size_bytes = serializers.IntegerField(source="source_file.size_bytes", read_only=True)
    email_from = serializers.CharField(source="source_file.email_message.sender", read_only=True)
    email_subject = serializers.CharField(source="source_file.email_message.subject", read_only=True)
    email_received_at = serializers.DateTimeField(source="source_file.email_message.received_at", read_only=True)
    account_email = serializers.CharField(source="source_file.email_message.account_email", read_only=True)
    text_method_label = serializers.CharField(source="get_text_method_display", read_only=True)
    note = serializers.SerializerMethodField()
    can_retry = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()

    def get_summary(self, obj) -> dict | None:
        """Main values for the documents list (None until values are found)."""
        found = getattr(obj, "extraction", None)  # missing reverse one-to-one -> None
        if found is None:
            return None
        d = found.data or {}
        is_sale = obj.document_type == "sales_invoice"
        return {
            "number": d.get("number"),
            "date": d.get("date"),
            "party": (d.get("buyer_name") if is_sale else d.get("seller_name")),
            "total": d.get("total"),
            "currency": d.get("currency"),
            "warnings": len(found.warnings or []),
            "duplicate": found.duplicate_of_id is not None,
        }

    def get_can_retry(self, obj) -> bool:
        return can_retry(obj)

    def get_note(self, obj) -> str:
        if obj.status in (DocumentStatus.WAITING, DocumentStatus.READING) and can_retry(obj):
            return (
                "This has not moved for a few minutes. Check the worker window is open "
                "(start-worker.bat or `python manage.py run_worker`), or press Read again."
            )
        if obj.text_method == TextMethod.OCR_NEEDED and obj.status == DocumentStatus.WAITING:
            return "Scanned document: waiting for OCR to read it. This takes a few seconds per page."
        if obj.status == DocumentStatus.WAITING:
            return "Waiting for the worker. Is `python manage.py run_worker` running?"
        return ""

    class Meta:
        model = Document
        fields = [
            "id",
            "status",
            "status_label",
            "document_type",
            "document_type_label",
            "page_count",
            "text_method",
            "text_method_label",
            "note",
            "can_retry",
            "summary",
            "error_message",
            "kind",
            "filename",
            "mime_type",
            "size_bytes",
            "email_from",
            "email_subject",
            "email_received_at",
            "account_email",
            "language",
            "country",
            "country_confidence",
            "country_by_user",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DocumentListQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=DocumentStatus.choices, required=False)
    kind = serializers.ChoiceField(choices=FileKind.choices, required=False)


class PageSerializer(serializers.ModelSerializer):
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    mean_confidence = serializers.SerializerMethodField()

    def get_mean_confidence(self, obj) -> float | None:
        if not obj.words:
            return None
        return round(sum(w.get("c", 1) for w in obj.words) / len(obj.words), 3)

    words = serializers.JSONField(help_text='[{"t": text, "b": [x0, y0, x1, y1] as 0-1 fractions, "c": confidence}]')

    class Meta:
        model = OCRResult
        fields = [
            "page_number",
            "method",
            "method_label",
            "width",
            "height",
            "mean_confidence",
            "text",
            "words",
            "layout",
        ]
        read_only_fields = fields


class LineItemSerializer(serializers.Serializer):
    description = serializers.CharField(allow_null=True, required=False, allow_blank=True)
    hsn = serializers.CharField(allow_null=True, required=False, allow_blank=True)
    qty = serializers.FloatField(allow_null=True, required=False)
    rate = serializers.FloatField(allow_null=True, required=False)
    gst_rate = serializers.FloatField(allow_null=True, required=False)
    amount = serializers.FloatField(allow_null=True, required=False)


class TaxLineSerializer(serializers.Serializer):
    type = serializers.CharField(max_length=12, help_text="Tax code from rules/taxes.json, e.g. VAT, GST, CGST")
    label = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=120)
    rate = serializers.FloatField(allow_null=True, required=False, help_text="Percent, e.g. 19")
    base = serializers.FloatField(allow_null=True, required=False, help_text="Amount the tax is on")
    amount = serializers.FloatField(allow_null=True, required=False)
    included = serializers.BooleanField(default=False, help_text="Already inside the total (inkl. MwSt.)")


class ExtractedDataSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=list(rules.DOC_TYPES.items()), allow_null=True, required=False)
    number = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    date = serializers.CharField(allow_null=True, required=False, allow_blank=True, help_text="YYYY-MM-DD")
    due_date = serializers.CharField(allow_null=True, required=False, allow_blank=True, help_text="YYYY-MM-DD")
    seller_name = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    seller_gstin = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=20)
    seller_tax_id = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=30)
    buyer_name = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    buyer_gstin = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=20)
    buyer_tax_id = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=30)
    place_of_supply = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    currency = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=10)
    against_invoice = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    payment_mode = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    payment_reference = serializers.CharField(allow_null=True, required=False, allow_blank=True, max_length=200)
    taxable_value = serializers.FloatField(allow_null=True, required=False)
    cgst = serializers.FloatField(allow_null=True, required=False)
    sgst = serializers.FloatField(allow_null=True, required=False)
    igst = serializers.FloatField(allow_null=True, required=False)
    cess = serializers.FloatField(allow_null=True, required=False)
    round_off = serializers.FloatField(allow_null=True, required=False)
    total = serializers.FloatField(allow_null=True, required=False)
    tax_lines = TaxLineSerializer(many=True, required=False, max_length=50)
    line_items = LineItemSerializer(many=True, required=False, max_length=500)

    def to_representation(self, instance):
        if isinstance(instance, dict) and "tax_lines" not in instance:
            # Read before L4: show the CGST / SGST / IGST / Cess columns as tax lines and the GSTIN as tax ID.
            instance = {**instance}
            rules.sync_taxes(instance, lines_win=False)
            for side in ("seller", "buyer"):
                instance.setdefault(f"{side}_tax_id", instance.get(f"{side}_gstin"))
        return super().to_representation(instance)


class ExtractionSerializer(serializers.ModelSerializer):
    data = ExtractedDataSerializer()
    machine_data = ExtractedDataSerializer()
    warnings = serializers.ListField(child=serializers.CharField())
    confidence = serializers.DictField(child=serializers.FloatField(), help_text="OCR confidence 0-1 per value")
    uncertain = serializers.DictField(
        child=serializers.CharField(), help_text="Values that can be read more than one way: field -> reason"
    )
    originals = serializers.DictField(help_text='As printed: field -> {"label": ..., "value": ...}')
    document_type = serializers.CharField(source="document.document_type")
    status = serializers.CharField(source="document.status")
    language = serializers.CharField(source="document.language")
    country = serializers.CharField(source="document.country")
    country_confidence = serializers.FloatField(source="document.country_confidence", allow_null=True)
    country_reasons = serializers.ListField(source="document.country_reasons", child=serializers.CharField())
    country_by_user = serializers.BooleanField(source="document.country_by_user")
    country_choices = serializers.SerializerMethodField()
    tax_ids = serializers.SerializerMethodField(
        help_text='{"seller": {"value", "type", "name", "format", "checksum", "official": "not_checked"}, "buyer": ...}'
    )
    tax_types = serializers.SerializerMethodField()
    duplicate_of = serializers.SerializerMethodField()
    translation = serializers.SerializerMethodField(
        help_text='L5: {"available", "reason", "engine", "texts": {original: english}, "numbers_differ": [original]}'
    )

    def get_translation(self, obj) -> dict | None:
        from . import translation

        language = obj.document.language
        if language not in translation.LANGUAGES:
            return None
        saved = obj.translations or {}
        texts = saved.get("texts", {}) if saved.get("language") == language else {}
        return {
            **translation.status(language),
            "engine": saved.get("engine") or translation.ENGINE,
            "texts": texts,
            "numbers_differ": [k for k, v in texts.items() if translation.numbers_differ(k, v)],
        }

    def get_tax_ids(self, obj) -> dict:
        return rules.tax_id_status(obj.data or {}, obj.document.country or None)

    def get_tax_types(self, obj) -> list[dict]:
        from .rules import get

        return [{"code": t.code, "name": t.name} for t in get().taxes.types]

    def get_duplicate_of(self, obj) -> dict | None:
        original = obj.duplicate_of
        if original is None or original.user_id != obj.document.user_id:
            return None
        return {"id": str(original.pk), "filename": original.source_file.filename, "status": original.status}

    def get_country_choices(self, obj) -> list[dict]:
        from .rules import get

        return [{"code": c.code, "name": c.name} for c in sorted(get().countries.values(), key=lambda c: c.name)]

    class Meta:
        model = Extraction
        fields = [
            "data",
            "machine_data",
            "warnings",
            "confidence",
            "uncertain",
            "originals",
            "language",
            "country",
            "country_confidence",
            "country_reasons",
            "country_by_user",
            "country_choices",
            "tax_ids",
            "tax_types",
            "duplicate_of",
            "translation",
            "edited",
            "approved_at",
            "document_type",
            "status",
            "updated_at",
        ]
        read_only_fields = fields


class ExtractionUpdateSerializer(serializers.Serializer):
    data = ExtractedDataSerializer()
    approve = serializers.BooleanField(default=False)


class CountryUpdateSerializer(serializers.Serializer):
    country = serializers.CharField(
        allow_blank=True, max_length=2, help_text='Country code such as "DE", or "" for not sure'
    )

    def validate_country(self, value):
        from .rules import get

        value = value.upper()
        if value and value not in get().countries:
            raise serializers.ValidationError("Unknown country.")
        return value


class ApproveManySerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=500)


class ApproveManyResultSerializer(serializers.Serializer):
    approved = serializers.IntegerField()


class ExportQuerySerializer(serializers.Serializer):
    file = serializers.ChoiceField(choices=["xlsx", "csv"], default="xlsx")
    table = serializers.ChoiceField(
        choices=["documents", "items", "taxes"],
        default="documents",
        help_text="CSV only: one row per document, per line item or per tax line",
    )
    only_approved = serializers.BooleanField(default=False)
    document_type = serializers.ChoiceField(choices=DocumentType.choices, required=False)


class AutoImportSerializer(serializers.ModelSerializer):
    days_back = serializers.IntegerField(min_value=1, max_value=365)

    class Meta:
        model = AutoImportSetting
        fields = ["enabled", "days_back", "last_run_at", "last_result"]
        read_only_fields = ["last_run_at", "last_result"]


class AutoImportRunSerializer(serializers.Serializer):
    checked = serializers.IntegerField()
    imported = serializers.IntegerField()
    duplicates = serializers.IntegerField()
    skipped = serializers.IntegerField()
    error = serializers.CharField(allow_blank=True)


class DashboardQuerySerializer(serializers.Serializer):
    month = serializers.RegexField(r"^\d{4}-(0[1-9]|1[0-2])$", required=False, help_text="YYYY-MM, default this month")


class DashboardSerializer(serializers.Serializer):
    month = serializers.CharField()
    totals = serializers.DictField(child=serializers.FloatField())
    counts = serializers.DictField(child=serializers.IntegerField())
    status_counts = serializers.DictField(child=serializers.IntegerField())
    top_vendors = serializers.ListField(child=serializers.DictField())
    top_customers = serializers.ListField(child=serializers.DictField())
    months = serializers.ListField(child=serializers.DictField())
