"""Renommage des modèles IA historiques sans perte de données.

- QuizGenereClaude -> QuizGenereIA
- AIAnalysisRequest.gpt_response -> llm_response
- related_name quiz_generes_claude -> quiz_generes_ia

Ce sont des opérations de renommage, pas des suppressions/créations : les
données existantes sont conservées.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('analytics', '0023_alter_blocanalyticssummary_aide_check_reponse'),
    ]

    operations = [
        migrations.RenameModel(
            old_name='QuizGenereClaude',
            new_name='QuizGenereIA',
        ),
        migrations.RenameField(
            model_name='aianalysisrequest',
            old_name='gpt_response',
            new_name='llm_response',
        ),
        migrations.AlterField(
            model_name='aianalysisrequest',
            name='llm_response',
            field=models.TextField(
                blank=True,
                help_text='Réponse brute du fournisseur LLM configuré.',
            ),
        ),
        migrations.AlterField(
            model_name='quizgenereia',
            name='apprenant',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='quiz_generes_ia',
                to='users.apprenant',
            ),
        ),
        migrations.AlterField(
            model_name='quizgenereia',
            name='quiz_source',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='quiz_generes_ia',
                to='evaluations.quiz',
            ),
        ),
        migrations.AlterModelOptions(
            name='quizgenereia',
            options={
                'ordering': ['-created_at'],
                'verbose_name': 'Quiz généré par IA',
                'verbose_name_plural': 'Quiz générés par IA',
            },
        ),
    ]
