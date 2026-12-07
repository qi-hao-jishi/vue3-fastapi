import { fileURLToPath, URL } from "node:url"; // Node 内置模块, 下面用来把 URL 转成绝对路径

import { defineConfig } from "vite"; // Vite 配置辅助函数, 提供类型提示和自动补全
import vue from "@vitejs/plugin-vue"; // 让 Vite 能解析 .vue 单文件组件 (template/script/style)
import vueJsx from "@vitejs/plugin-vue-jsx"; // 支持用 JSX/TSX 语法写组件
import AutoImport from "unplugin-auto-import/vite"; // API 自动导入插件: 代码里不写 import 也能直接用 ElMessage 等函数
import Components from "unplugin-vue-components/vite"; // 组件自动导入插件: 模板里不手动 import/注册也能直接用组件
import { ElementPlusResolver } from "unplugin-vue-components/resolvers"; // Element Plus 解析器, 告诉上面两个插件如何按需找到 EP 的组件和 API

// https://vitejs.dev/config/
// 自动导入 ElementPlus 图标 https://element-plus.org/zh-CN/component/icon.html#%E5%9F%BA%E7%A1%80%E7%94%A8%E6%B3%95
export default defineConfig({
  plugins: [
    vue(), // 启用 .vue 单文件组件编译
    vueJsx(), // 启用 JSX/TSX 语法支持
    AutoImport({
      resolvers: [ElementPlusResolver()], // 自动导入 Element Plus 相关函数，如：ElMessage, ElMessageBox... (带样式), 类型声明生成在 auto-imports.d.ts
    }),
    Components({
      resolvers: [ElementPlusResolver()], // 按需自动导入 Element Plus 组件, 同时自动注册 src/components 下的本地组件 (如 MyTable), 类型声明生成在 components.d.ts
    }),
  ],
  resolve: {
    alias: {
      // 路径别名: "@" 指向 src 目录, 代码里可写 import xxx from "@/xxx", 避免层层相对路径
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  css: {
    // css 预处理器相关配置
    preprocessorOptions: {
      less: {
        math: "always", // less 数学运算模式: "always" 表示数学表达式在任何位置都能计算 (不限于括号内)
      },
    },
  },
  server: {
    // 开发服务器配置 (仅 npm run dev 时生效, 与打包产物无关)
    host: "127.0.0.1", // 请务必指定精确ip, 否则可能会Cookie无法写入 (这里localhost -> 127.0.0.1)
    strictPort: false, // 设为 true 时若端口已被占用则会直接退出，而不是尝试下一个可用端口
    https: false, // 是否启用 https
  },
});
