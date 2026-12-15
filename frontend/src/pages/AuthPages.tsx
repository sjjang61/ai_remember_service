import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { FieldError, Input, Label } from "@/components/ui/input";
import { useLogin, useSignup } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";

const loginSchema = z.object({
  email: z.string().email("이메일 형식을 확인해 주세요."),
  password: z.string().min(1, "비밀번호를 입력해 주세요."),
});
type LoginValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const login = useLogin();
  const { register, handleSubmit, formState } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });
  return (
    <Card className="mx-auto max-w-md">
      <h1 className="text-2xl font-semibold">로그인</h1>
      <form
        className="mt-6 space-y-4"
        onSubmit={handleSubmit(async (v) => {
          await login.mutateAsync(v);
          nav(loc.state?.from ?? "/spaces", { replace: true });
        })}
        noValidate
      >
        <div>
          <Label htmlFor="email">이메일</Label>
          <Input id="email" type="email" autoComplete="email" {...register("email")} />
          <FieldError message={formState.errors.email?.message} />
        </div>
        <div>
          <Label htmlFor="password">비밀번호</Label>
          <Input id="password" type="password" autoComplete="current-password" {...register("password")} />
          <FieldError message={formState.errors.password?.message} />
        </div>
        {login.error && <Alert tone="warning">{errorMessage(login.error)}</Alert>}
        <Button type="submit" className="w-full" disabled={formState.isSubmitting}>
          로그인
        </Button>
      </form>
      <p className="mt-4 text-center text-warm-600">
        처음이신가요? <Link to="/signup">가입하기</Link>
      </p>
    </Card>
  );
}

const signupSchema = z
  .object({
    email: z.string().email("이메일 형식을 확인해 주세요."),
    nickname: z.string().min(1, "이름(닉네임)을 입력해 주세요.").max(50),
    password: z.string().min(8, "비밀번호는 8자 이상이에요.").max(128),
    password2: z.string(),
    birth_year: z.string().optional(),
  })
  .refine((v) => v.password === v.password2, { path: ["password2"], message: "비밀번호가 서로 달라요." });
type SignupValues = z.infer<typeof signupSchema>;

export function SignupPage() {
  const nav = useNavigate();
  const signup = useSignup();
  const { register, handleSubmit, formState } = useForm<SignupValues>({ resolver: zodResolver(signupSchema) });
  return (
    <Card className="mx-auto max-w-md">
      <h1 className="text-2xl font-semibold">가입하기</h1>
      <form
        className="mt-6 space-y-4"
        noValidate
        onSubmit={handleSubmit(async (v) => {
          await signup.mutateAsync({
            email: v.email,
            password: v.password,
            nickname: v.nickname,
            birth_year: v.birth_year ? Number(v.birth_year) : null,
          });
          nav("/spaces", { replace: true });
        })}
      >
        <div>
          <Label htmlFor="email">이메일</Label>
          <Input id="email" type="email" autoComplete="email" {...register("email")} />
          <FieldError message={formState.errors.email?.message} />
        </div>
        <div>
          <Label htmlFor="nickname">불리고 싶은 이름</Label>
          <Input id="nickname" autoComplete="nickname" {...register("nickname")} />
          <FieldError message={formState.errors.nickname?.message} />
        </div>
        <div>
          <Label htmlFor="password">비밀번호 (8자 이상)</Label>
          <Input id="password" type="password" autoComplete="new-password" {...register("password")} />
          <FieldError message={formState.errors.password?.message} />
        </div>
        <div>
          <Label htmlFor="password2">비밀번호 확인</Label>
          <Input id="password2" type="password" autoComplete="new-password" {...register("password2")} />
          <FieldError message={formState.errors.password2?.message} />
        </div>
        <div>
          <Label htmlFor="birth_year">태어난 해 (선택)</Label>
          <Input id="birth_year" inputMode="numeric" placeholder="예: 1985" {...register("birth_year")} />
        </div>
        {signup.error && <Alert tone="warning">{errorMessage(signup.error)}</Alert>}
        <Button type="submit" className="w-full" disabled={formState.isSubmitting}>
          가입하기
        </Button>
      </form>
    </Card>
  );
}
