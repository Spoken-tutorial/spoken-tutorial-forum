from django import forms
from django.core.cache import cache

from spoken_auth.models import TutorialDetails, TutorialResources, FossCategory
from django.db.models import Q
tutorials = (
    ("Select a Tutorial", "Select a Tutorial"),
)
minutes = ()
seconds = ()


def get_category_choices():
    """The FOSS categories of the main site, read at most once an hour (not only when the site starts)."""
    choices = cache.get('new-question:categories')
    if choices is None:
        names = TutorialResources.objects.filter(
            Q(status=1) | Q(status=2),
            language__name='English',
            tutorial_detail__foss__show_on_homepage=1
        ).values_list('tutorial_detail__foss__foss', flat=True).distinct()
        choices = [(name, name) for name in sorted(names, key=lambda name: name.lower() if name else "")]
        cache.set('new-question:categories', choices, 3600)
    return [('', 'Select a Category')] + choices


class NewQuestionForm(forms.Form):
    category = forms.ChoiceField(
        choices=get_category_choices,
        widget=forms.Select(attrs={}), required=True, error_messages={'required': 'State field is required.'})
    title = forms.CharField(max_length=200)
    body = forms.CharField(widget=forms.Textarea())

    def __init__(self, *args, **kwargs):
        category = kwargs.pop('category', None)
        selecttutorial = kwargs.pop('tutorial', None)

        select_min = kwargs.pop('minute_range', None)
        select_sec = kwargs.pop('second_range', None)
        super(NewQuestionForm, self).__init__(*args, **kwargs)
        tutorial_choices = (
            ("Select a Tutorial", "Select a Tutorial"),
        )
        # Minute/second: when coming from spoken website link we get pre-filled values;
        # otherwise show full range so user can select.
        if select_min is not None or select_sec is not None:
            minutes = ([(select_min, select_min)] if select_min is not None else [("", "min")] + [(str(i), str(i)) for i in range(60)])
            seconds = ([(select_sec, select_sec)] if select_sec is not None else [("", "sec")] + [(str(i), str(i)) for i in range(60)])
        else:
            minutes = [("", "min")] + [(str(i), str(i)) for i in range(60)]
            seconds = [("", "sec")] + [(str(i), str(i)) for i in range(60)]

        if not category and args and 'category' in args[0] and args[0]['category']:
            category = args[0]['category']
        if FossCategory.objects.filter(foss=category).exists():
            self.fields['category'].initial = category
            tutorials = TutorialDetails.objects.using('spoken').filter(foss__foss=category)
            for tutorial in tutorials:
                tutorial_choices += ((tutorial.tutorial, tutorial.tutorial),)
            self.fields['tutorial'] = forms.CharField(widget=forms.Select(choices=tutorial_choices))
            if TutorialDetails.objects.using('spoken').filter(tutorial=selecttutorial).exists():
                self.fields['tutorial'].initial = selecttutorial

                self.fields['minute_range'] = forms.CharField(widget=forms.Select(choices=minutes))
                self.fields['second_range'] = forms.CharField(widget=forms.Select(choices=seconds))
                if select_min is not None:
                    self.fields['minute_range'].initial = select_min
                if select_sec is not None:
                    self.fields['second_range'].initial = select_sec
            else:
                self.fields['minute_range'] = forms.CharField(widget=forms.Select(choices=minutes))
                self.fields['second_range'] = forms.CharField(widget=forms.Select(choices=seconds))
                if select_min is not None:
                    self.fields['minute_range'].initial = select_min
                if select_sec is not None:
                    self.fields['second_range'].initial = select_sec
        else:
            self.fields['tutorial'] = forms.CharField(widget=forms.Select(choices=tutorial_choices))
            self.fields['minute_range'] = forms.CharField(widget=forms.Select(choices=minutes))
            self.fields['second_range'] = forms.CharField(widget=forms.Select(choices=seconds))
            if select_min is not None:
                self.fields['minute_range'].initial = select_min
            if select_sec is not None:
                self.fields['second_range'].initial = select_sec


class AnswerQuesitionForm(forms.Form):
    question = forms.IntegerField(widget=forms.HiddenInput())
    body = forms.CharField(widget=forms.Textarea())
