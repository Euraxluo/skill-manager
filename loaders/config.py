"""
配置文件驱动的Loader加载器
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Dict, Any, List

from .registry import LoaderRegistry

logger = logging.getLogger(__name__)


class LoaderConfig:
    """从YAML配置文件加载和初始化loaders"""
    
    @staticmethod
    async def load_from_file(config_path: str) -> Dict[str, int]:
        """
        从配置文件加载所有loaders
        
        Args:
            config_path: loaders.yaml配置文件路径
        
        Returns:
            同步结果 {namespace: skill_count}
        """
        config_file = Path(config_path)
        if not config_file.exists():
            logger.warning(f"Config file not found: {config_path}")
            return {}
        
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        if config is None:
            raise ValueError(
                f"Invalid loader config at '{config_path}': file is empty. "
                "Expected a YAML mapping with keys like 'skills_directory' and 'loaders'."
            )
        if not isinstance(config, dict):
            raise ValueError(
                f"Invalid loader config at '{config_path}': top-level YAML must be a mapping/object, "
                f"got {type(config).__name__}."
            )
        
        skills_dir = Path(config.get('skills_directory', '.skills'))
        loaders_config = config.get('loaders', [])
        if not isinstance(loaders_config, list):
            raise ValueError(
                f"Invalid loader config at '{config_path}': 'loaders' must be a list, "
                f"got {type(loaders_config).__name__}."
            )
        
        # 初始化所有loaders
        for idx, loader_cfg in enumerate(loaders_config):
            if not isinstance(loader_cfg, dict):
                raise ValueError(
                    f"Invalid loader config at '{config_path}': loaders[{idx}] must be a mapping/object, "
                    f"got {type(loader_cfg).__name__}."
                )
            missing = [k for k in ("name", "type", "namespace") if k not in loader_cfg]
            if missing:
                raise ValueError(
                    f"Invalid loader config at '{config_path}': loaders[{idx}] is missing required keys: "
                    f"{', '.join(missing)}."
                )
            if not loader_cfg.get('enabled', True):
                logger.info(f"Skipping disabled loader: {loader_cfg['name']}")
                continue
            
            try:
                await LoaderConfig._init_loader(loader_cfg)
            except Exception as e:
                raise ValueError(
                    f"Failed to initialize loader at loaders[{idx}] ('{loader_cfg.get('name', '<unnamed>')}'): {e}"
                ) from e
        
        # 同步所有loaders
        return await LoaderRegistry.sync_all(skills_dir)
    
    @staticmethod
    async def _init_loader(loader_cfg: Dict[str, Any]):
        """初始化单个loader"""
        name = loader_cfg['name']
        loader_type = loader_cfg['type']
        namespace = loader_cfg['namespace']
        config = loader_cfg.get('config', {})
        
        # 环境变量替换
        config = LoaderConfig._replace_env_vars(config)
        
        if loader_type == 's3':
            loader = await LoaderConfig._create_s3_loader(config)
        elif loader_type == 'filesystem':
            loader = await LoaderConfig._create_filesystem_loader(config, namespace)
        else:
            raise ValueError(
                f"Invalid loader config for '{name}': unknown loader type '{loader_type}'. "
                "Supported types are: s3, filesystem."
            )

        # 注册到registry
        LoaderRegistry.register(name, loader, namespace)
    
    @staticmethod
    async def _create_s3_loader(config: Dict[str, Any]):
        """创建S3 Loader"""
        from .s3.s3_loader import SplitBrainS3Loader

        bucket_name = config.get('bucket') or config.get('bucket_name')
        if not bucket_name:
            raise ValueError("S3 loader config requires 'bucket' (or 'bucket_name').")

        loader = SplitBrainS3Loader(
            bucket_name=bucket_name,
            prefix=config.get('prefix', ''),
            cache_dir=config.get('cache_dir', '/tmp/skill_manager_skills'),
            cache_ttl_hours=config.get('cache_ttl_hours', 24),
            max_concurrent_downloads=config.get('max_concurrent_downloads', 10),
            endpoint_url=config.get('endpoint_url'),
            aws_access_key_id=config.get('aws_access_key_id'),
            aws_secret_access_key=config.get('aws_secret_access_key'),
            region_name=config.get('region_name'),
        )
        await loader.initialize()
        return loader
    
    @staticmethod
    async def _create_filesystem_loader(config: Dict[str, Any], namespace: str):
        """创建Filesystem Loader"""
        from .filesystem.filesystem_loader import FilesystemSkillLoader
        
        loader = FilesystemSkillLoader(
            source_dir=config.get('source_dir'),
            use_symlink=config.get('use_symlink', False),
            namespace=namespace,
        )
        await loader.initialize()
        return loader
    
    @staticmethod
    def _replace_env_vars(config: Dict[str, Any]) -> Dict[str, Any]:
        """递归替换配置中的环境变量占位符 ${VAR_NAME}。"""

        def _replace(value: Any) -> Any:
            if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
                env_var = value[2:-1]
                return os.environ.get(env_var, value)
            if isinstance(value, dict):
                return {k: _replace(v) for k, v in value.items()}
            if isinstance(value, list):
                return [_replace(v) for v in value]
            return value

        return _replace(config)
