<script setup lang="ts">
// 登录/注册页面：表单校验 -> 密码加密 -> 调用接口 -> 存储用户信息 -> 跳转首页
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import type { FormInstance, FormRules } from "element-plus";
import { User, Lock } from "@element-plus/icons-vue"; // 输入框前缀图标
import { userLogin, userSignUp } from "@/apis/index"; // 登录、注册接口
import { encryptContent } from "@/utils/encryption"; // 密码加密工具
import { useUserStore } from "@/stores"; // Pinia 用户状态仓库
import { setLocal } from "@/request/auth"; // localStorage 持久化工具

const router = useRouter(); // 路由实例，用于登录成功后跳转
const userStore = useUserStore(); // 用户 store，保存登录态

// 表单实例
const loginRef = ref<FormInstance>();

// 用户信息
const userInfo = reactive({//reactive响应式的
  name: "admin",
  password: "123456",
});

// 表单校验规则
const loginRules = reactive<FormRules>({
  name: [{ required: true, message: "请输入用户名", trigger: "blur" }],
  password: [{ required: true, message: "请输入密码", trigger: "blur" }],
});

/**
 * 提交表单（登录 / 注册共用）
 * @param formEl el-form 组件实例，用于触发校验
 * @param type   "login" 登录 | "signup" 注册
 */
const submitForm = async (formEl: FormInstance | undefined, type: "login" | "signup") => {
  if (!formEl) return; // 表单未挂载时直接退出

  // validate：校验通过 valid 为 true，失败时 fields 包含各字段的错误信息
  //参数是回调函数,执行完成了会自动执行回调函数
  await formEl.validate(async (valid, fields) => {
    if (valid) {
      // 密码经 encryptContent 加密后再传输，避免明文出现在请求体中
      let params = { name: userInfo.name, password: encryptContent(userInfo.password) };

      // 根据 type 调用对应接口；通过解构从 axios 响应中取出 data.data（后端包裹的业务数据）
      let resp: any;
      type == "login" &&
        ({
          data: { data: resp },
        } = await userLogin(params));
      type == "signup" &&
        ({
          data: { data: resp },
        } = await userSignUp(params));

      // 保存用户信息：一份进 Pinia（内存态），一份进 localStorage（刷新后恢复登录态）
      userStore.user = resp;
      setLocal("userInfo", resp);

      router.push("/"); // 登录成功，跳转首页
    } else {
      ElMessage.warning("数据校验失败!");
      console.log("error submit!", fields);
    }
  });
};
</script>

<template>
  <!-- page：全屏背景容器；card：居中的半透明登录卡片 -->
  <div class="page">
    <div class="card">
      <div class="title">Demo</div>

      <!-- 表单：model 绑定数据，rules 绑定校验规则，label-width=0 隐藏标签列 -->
      <el-form ref="loginRef" :model="userInfo" :rules="loginRules" label-width="0px" class="content">
        <el-form-item prop="name">
          <el-input v-model="userInfo.name" placeholder="用户名" maxlength="20">
            <!-- **插槽 输入框**前面追加内容**** -->
            <template #prepend>
              <el-button :icon="User" />
            </template>
            <template #append>
              <el-button :icon="User" />
            </template>
            
          </el-input>
        </el-form-item>

        <!-- 密码输入框：show-password 提供明文切换按钮 -->
        <el-form-item prop="password">
          <el-input type="password" placeholder="密码" v-model="userInfo.password" show-password maxlength="32">
            <template #prepend>
              <el-button :icon="Lock" />
            </template>
          </el-input>
        </el-form-item>
      </el-form>

      <!-- 操作按钮：注册与登录共用 submitForm，靠 type 参数区分 -->
      <div class="btn">
        <el-button type="success" @click="submitForm(loginRef, 'signup')">注册</el-button>
        <el-button type="primary" @click="submitForm(loginRef, 'login')">登录</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped lang="less">
/* 全屏背景层 */
.page {
  position: relative;
  width: 100%;
  height: 100%;
  /* 每日一图 */
  background-image: url(https://open.saintic.com/api/bingPic);
  background-size: 100%;

  /* 登录卡片：absolute + translate 实现水平垂直居中，半透明白底透出背景图 */
  .card {
    width: 350px;
    border-radius: 5px;
    background: rgba(255, 255, 255, 0.4);
    position: absolute;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);

    .title {
      height: 50px;
      line-height: 50px;
      text-align: center;
      font-size: 20px;
      color: #000000;
      border-bottom: 1px solid #ddd;
    }

    .content {
      padding: 30px 30px 0px;
    }

    .btn {
      text-align: center;
      padding-bottom: 30px;
    }
  }
}
</style>
