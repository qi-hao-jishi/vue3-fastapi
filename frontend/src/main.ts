import { createApp } from "vue";
import { createPinia } from "pinia";
// import * as ElementPlusIconsVue from "@element-plus/icons-vue"; // ElementPlus 图标

import App from "./App.vue";
import router from "./router";

import "./assets/css/main.css";

const app = createApp(App);

app.use(createPinia());
app.use(router);
// for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
//   app.component(key, component);
// }


// 是吧这个vue示例挂载到index.html里id为app的div上, 也就是把vue示例渲染到这个div里
app.mount("#app");
