from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0003_property_properties__status_5b95bb_idx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='property',
            name='video_file',
            field=models.FileField(blank=True, null=True, upload_to='properties/videos/'),
        ),
    ]
