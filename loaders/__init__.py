


from loaders.filesystem.filesystem_loader import (
    FilesystemSkillLoader,
    load_skills_from_directory,
    load_skills_from_multiple_directories
)
from loaders.s3.s3_loader import (
    SplitBrainS3Loader as S3SkillLoader, # Alias for compatibility
    PriorityDownloadQueue
)

# Optional: if you still want to expose s3.models
from loaders.s3.models import SkillIndex, SkillMetadata, DownloadTask

__all__ = [
    # Loaders
    'FilesystemSkillLoader',
    'S3SkillLoader',
    
    # Models
    'SkillIndex',
    'SkillMetadata',
    'DownloadTask',
    
    # Utilities
    'PriorityDownloadQueue',
    
    # Convenience functions
    'load_skills_from_directory',
    'load_skills_from_multiple_directories',
]
