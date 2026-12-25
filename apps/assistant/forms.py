from django import forms


class RenameConversationForm(forms.Form):
    title = forms.CharField(
        max_length=160,
        label="Chat name",
        strip=True,
        error_messages={"required": "Enter a name for this chat.", "max_length": "Keep the name under 160 characters."},
    )

    def clean_title(self):
        title = " ".join(self.cleaned_data["title"].split())
        if not title:
            raise forms.ValidationError("Enter a name for this chat.")
        return title


class MessageForm(forms.Form):
    content = forms.CharField(
        max_length=4000,
        label="What would you like help with?",
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Describe what you need, want to compare, or want to budget."}),
    )

