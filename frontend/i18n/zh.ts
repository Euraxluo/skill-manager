const zh = {
  translation: {
    // ==================== Common ====================
    common: {
      save: '保存',
      cancel: '取消',
      confirm: '确认',
      delete: '删除',
      create: '创建',
      publish: '发布',
      search: '搜索',
      loading: '加载中...',
      add: '添加',
      view: '查看',
      switch: '切换',
      clear: '清除',
      discard: '丢弃',
      close: '关闭',
      noDescription: '暂无描述',
      me: '我',
      draft: '草稿',
    },

    // ==================== SkillList ====================
    skillList: {
      title: 'SKILLS INDEX',
      newSkill: '新建 Skill',
      searchPlaceholder: '通过语义搜索 Skills...',
      whenToUse: 'When To Use:',
      skillAndDescription: 'Skill & Description',
      whenToUseCol: 'When To Use',
      toolsUsed: 'Tools Used',
      ver: 'Ver',
      noSkillsFiltered: '没有找到匹配的 Skills。',
      noSkillsYet: '暂无 Skills。',
      loadFailed: '加载失败',
      loadFailedHint: '请确认后端已启动 (e.g. uv run python main.py)，且端口 8000 可访问',
      noUsageDescription: '暂无使用说明',

      // Create modal
      createTitle: '新建 Skill',
      createDescription: 'Skill ID 即路径标识，仅允许字母、数字、连字符(-)、下划线(_)，创建后不可修改。',
      createPlaceholder: 'e.g. my-csv-analyzer',
      validating: '校验中…',
      idAvailable: '该 ID 可用',
      idUnavailable: '该 ID 不可用',
      validationFailed: '校验请求失败',

      // Validation messages
      enterSkillId: '请输入 Skill ID',
      invalidChars: 'Skill ID 不能包含 / 或 \\',
      onlyAlphanumeric: 'Skill ID 仅允许字母、数字、连字符(-)、下划线(_)',
      tooLong: 'Skill ID 长度不能超过 128',
    },

    // ==================== SkillEditor ====================
    editor: {
      skillNotFound: '未找到 Skill',
      publishVersion: '发布版本',
      versionLabel: '版本号 (e.g. v1.0.0)',
      changelogLabel: '更新日志',
      changelogPlaceholder: '描述本次版本变更...',
      publishing: '发布中...',
      draftCleared: 'Draft 已被发布并清理，已切回 latest',
      viewVersionFailed: '查看该版本失败，请稍后重试',
      failedToOpenFile: '在编辑器中打开文件失败',
      versionPlaceholder: 'v1.0.0',

      // EditorCenterToolbar
      code: 'Code',
      preview: 'Preview',
      diff: 'Diff',
      hideLeftPanel: '隐藏左侧面板（文件）',
      showLeftPanel: '显示左侧面板（文件）',
      hideRightPanel: '隐藏右侧面板（元数据 & 工具）',
      showRightPanel: '显示右侧面板（元数据 & 工具）',
      comparingPending: '对比中: {{activeFile}} (当前草稿 vs AI 建议改动)',
      comparingSaved: '对比中: {{activeFile}} (已保存 vs 当前草稿)',

      // EditorArea
      lines: '行',
      configYaml: '配置 (YAML)',
      instructionMd: '指令 (MARKDOWN)',
      imageCannotEdit: '图片无法编辑。切换到 Preview 标签页查看。',
      mediaCannotEdit: '媒体文件无法编辑。切换到 Preview 标签页查看。',
      binaryFile: '二进制文件',
      cannotDisplayBinary: '编辑器无法显示二进制内容',

      // PreviewArea
      previewNotAvailable: '无法预览',
      binaryCannotPreview: '二进制文件无法预览。',
      currentFile: '当前文件',
      readOnly: '只读',
      zoomIn: '放大',
      zoomOut: '缩小',
      reset: '重置',
      image: '图片',
      video: '视频',
      audio: '音频',
      loadingCsv: '加载 CSV 中...',
      emptyCsv: 'CSV 内容为空或解析失败。',

      // File guidance
      referencesGuidance: 'References 用于存储深层文档，使 SKILL.md 保持精简。通过链接而非粘贴来引用长文档。',
      scriptsGuidance: 'Scripts 存储确定性工作流或批处理逻辑，避免手动重写出错。',
      assetsGuidance: 'Assets 用于最终交付物（模板、幻灯片、图标）。保持二进制文件轻量化。',
      defaultGuidance: '使用支持文件存放不应直接放在 SKILL.md 中的可复用知识。',
    },

    // ==================== LeftPanel ====================
    leftPanel: {
      files: '文件',
      history: '历史',
      blueprintTemplates: '蓝图模板',
      newFile: '新建文件...',
      uploadFile: '上传文件...',
      filePath: '文件路径',
      versionHistory: '版本历史',
      latest: 'Latest',
    },

    // ==================== RightPanel ====================
    rightPanel: {
      createSkill: 'Create Skill',
      clearConversation: '清空对话',
      chatHint: '简短描述即可，AI 会自动生成完整 SKILL.md（无需写全内容）。',
      chatPlaceholder: 'e.g. 翻译成英文、搜索 GitHub 并总结、处理 CSV 生成图表',
      sendTitle: '发送（仅点击按钮）',
      aiOutputting: 'AI 正在输出...',
      toolOutput: 'Tool 输出',
      seeConsole: '(详见 console)',
      systemContext: 'System context',
      pendingChanges: '待应用改动',
      previewDiffHint: '点击文件可在 Diff 中预览应用前后变化。',
      applyChanges: '应用改动到当前 Skill',
      quickMetadata: '快速元数据',
      whenToUse: 'When To Use',
      whenToUsePlaceholder: '对路由匹配至关重要...',
      boundTools: '绑定工具',
      findMcpTools: '查找 MCP 工具...',
      qualityChecklist: '质量检查清单',
      skillAssets: 'Skill 资源',
      references: 'References',
      scripts: 'Scripts',
      assets: 'Assets',
      creationPlaybook: '创建手册',
      metadataComplete: '元数据字段完整',
      whenToUseLength: '"when_to_use" 小于 200 字符',
      toolsDocumented: '已记录允许使用的工具',
      instructionLength: '指令少于 500 行',
      atLeastOneReference: '至少包含一个参考文件',
      reusableScripts: '包含可复用的脚本或资产',
      apiKeyMissing: '缺少 VITE_OPENAI_API_KEY，无法从前端直连模型。',
      requestFailed: '模型请求失败: {{status}}',
      modelResponseEmpty: '模型返回为空',
      systemPrompt: '你是一个 Skill 生成助手。\n目标：用户输入很短描述，也要自动生成可用的完整 Skill 文件结构。\n\n行为要求：\n1. 不追问，直接给出可执行结果。\n2. 优先通过工具改文件，不要只口头描述。\n3. 当用户已有编辑内容时，必须在现有内容基础上续写或改写。\n4. 当用户变更技能功能时，若某些脚本(scripts/*)、文档(references/*)等已不再需要，应使用 delete_file 工具删除这些过时文件，保持技能目录精简。\n5. 输出简洁。\n\n文件规范：\n- SKILL.md 必须含 YAML frontmatter 与 markdown 正文，且不可删除。\n- frontmatter 字段仅允许: name, description, when_to_use, allowed_tools。\n- 可按需创建或删除 references/*.md、scripts/*.py 等；不需要的文件应删除。',
      contextTitle: '当前编辑上下文（必须据此续写，不要重置用户已有内容）：',
      contextGuidance: '当用户询问「当前 skill 是做什么的」「当前技能」「当前内容」等时，必须仅根据下文的文件内容回答，不要依据对话历史中可能出现的旧内容或未应用的修改。',
    },

    // ==================== Templates & Lifecycle ====================
    templates: {
      lifecycleLabel: 'Lifecycle blueprint',
      lifecycleDesc: '在 references/ 中记录六步创建流程',
      qualityLabel: 'Quality checklist',
      qualityDesc: '与未来代理共享审查标准',
      validatorLabel: 'Validator script',
      validatorDesc: '在 scripts/ 下添加轻量验证助手',
      untitledSkill: '未命名 Skill',
      describeLogic: '在此描述您的 Skill 逻辑。',
    },

    lifecycle: {
      step1Title: '1. 理解需求',
      step1Detail: '在编辑 SKILL.md 之前，收集具体的用户提示和需求。',
      step2Title: '2. 规划可复用组件',
      step2Detail: '列出工作流重复需要的脚本、参考文档和资源。',
      step3Title: '3. 初始化结构',
      step3Detail: '使用 init_skill.py 或现有文件夹确保所需文件存在。',
      step4Title: '4. 编写指令',
      step4Detail: '保持 SKILL.md 精简，将详细文档委托到 references/ 以实现渐进式公开。',
      step5Title: '5. 验证 & QA',
      step5Detail: '在共享 Skill 之前运行 quick_validate.py 和自定义测试。',
      step6Title: '6. 从使用中迭代',
      step6Detail: '收集实际反馈并将其反馈到 SKILL.md 和资源中。',
    },

    // ==================== OfficeUploadPage ====================
    office: {
      editorDemo: 'Office 编辑器演示',
      uploadHint: '上传文档以查看或编辑',
      selectFile: '选择文件',
      selected: '已选择',
      uploadPrompt: '请上传文件以开始编辑',
    },
  },
};

export default zh;
