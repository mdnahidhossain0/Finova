from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils import timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import IdentityVerification, Profile, User


class EmailLoginForm(AuthenticationForm):
    """Sign-in form: accounts are identified by email address."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        username = self.fields["username"]
        username.label = "Email address"
        # Stays type=text: email inputs do not expose the caret position.
        username.widget.attrs.update({
            "placeholder": "you@example.com",
            "inputmode": "email",
            "autocomplete": "username",
            "spellcheck": "false",
        })
        self.fields["password"].widget.attrs["placeholder"] = "Enter your password"


class RegistrationForm(UserCreationForm):
    name = forms.CharField(max_length=80)

    class Meta:
        model = User
        fields = ("name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Name is the first field, so it takes the initial focus rather than email.
        self.fields["email"].widget.attrs.pop("autofocus", None)
        self.fields["name"].widget.attrs.update({"autofocus": True, "autocomplete": "name", "placeholder": "Your name"})
        self.fields["email"].widget.attrs.update({"autocomplete": "email", "placeholder": "you@example.com", "spellcheck": "false"})
        self.fields["password1"].widget.attrs["placeholder"] = "At least 12 characters"
        self.fields["password2"].widget.attrs["placeholder"] = "Repeat your password"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            Profile.objects.update_or_create(
                user=user,
                defaults={"display_name": self.cleaned_data["name"].strip()},
            )
        return user


class ProfileForm(forms.ModelForm):
    display_name = forms.CharField(label="Name", max_length=80)
    country = forms.ChoiceField(
        label="Country",
        required=False,
        help_text="Balances stay in USD. Your country adds an approximate local-currency estimate.",
    )

    class Meta:
        model = Profile
        fields = ("display_name", "country", "timezone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.fx.services import countries

        self.fields["country"].choices = [("", "Not set"), *((item["code"], item["name"]) for item in countries())]

    def clean_timezone(self):
        value = self.cleaned_data["timezone"].strip()
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise forms.ValidationError("Choose a valid timezone, such as Asia/Dhaka or UTC.") from exc
        return value


class DeleteAccountForm(forms.Form):
    password = forms.CharField(widget=forms.PasswordInput)
    confirm = forms.BooleanField(label="I understand retained financial records will be pseudonymized, not deleted")


class IdentityVerificationForm(forms.Form):
    legal_name = forms.CharField(label="Full legal name", max_length=120)
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    country_code = forms.CharField(label="Country code", min_length=2, max_length=2, help_text="Two-letter ISO code, for example BD or US.")
    document_type = forms.ChoiceField(choices=IdentityVerification.DocumentType.choices)
    document_number = forms.CharField(max_length=80, widget=forms.PasswordInput(render_value=False))
    document_front = forms.FileField(
        label="Document photo (front or photo page)",
        error_messages={"required": "Capture this before submitting."},
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png", "capture": "environment"}),
    )
    document_back = forms.FileField(
        label="Document photo (back)",
        required=False,
        help_text="Needed for a national ID card or driving licence.",
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png", "capture": "environment"}),
    )
    face_still = forms.FileField(
        label="Face photo",
        error_messages={"required": "Capture this before submitting."},
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png", "capture": "user"}),
    )
    face_video = forms.FileField(
        label="Face video: look straight, then turn left, then turn right",
        error_messages={"required": "Capture this before submitting."},
        widget=forms.ClearableFileInput(attrs={"accept": "video/webm,video/mp4,video/quicktime", "capture": "user"}),
    )
    consent = forms.BooleanField(label="I confirm these identity details are accurate and may be reviewed for account verification")

    MEDIA_FIELDS = ("document_front", "document_back", "face_still", "face_video")

    def clean_country_code(self):
        code = self.cleaned_data["country_code"].strip().upper()
        countries = frozenset(
            "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ "
            "CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR "
            "GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP "
            "KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT "
            "MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW "
            "SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ "
            "UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split()
        )
        if code not in countries:
            raise forms.ValidationError("Enter a valid two-letter country code.")
        return code

    def clean_date_of_birth(self):
        value = self.cleaned_data["date_of_birth"]
        today = timezone.localdate()
        if value >= today or today.year - value.year > 120:
            raise forms.ValidationError("Enter a valid date of birth in the past.")
        return value

    def clean_document_number(self):
        number = self.cleaned_data["document_number"].strip()
        if len(number) < 4 or not number.isascii() or any(ord(char) < 32 for char in number):
            raise forms.ValidationError("Document number must contain at least four characters.")
        return number

    def clean(self):
        cleaned = super().clean()
        from .kyc_media import validate_media

        files = {field.upper(): cleaned.get(field) for field in self.MEDIA_FIELDS if cleaned.get(field)}
        try:
            self.media_types = validate_media(cleaned.get("document_type"), files)
        except forms.ValidationError as exc:
            for field, messages in exc.message_dict.items():
                self.add_error(field, messages)
        else:
            self.media_files = {kind: files[kind] for kind in self.media_types}
        return cleaned

