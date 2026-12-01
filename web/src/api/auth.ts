import { get, post } from './request'
import type { LoginRequest, LoginResponse, User } from '@/types'

/** 昵称规范化：后端 nickname 可能为空/缺失/异常（如 "???"、"？？？"、纯标点）。
 * 这类占位乱码一律视为无效，使用登录用户名，避免右上角显示乱码或空昵称。 */
function normalizeNickname(nickname: unknown, username: string): string {
  const n = nickname != null ? String(nickname).trim() : ''
  // 视为无效昵称：空，或由问号/标点/空白构成的占位串（如 "???"、"？？？"）
  const invalid = !n || /^[\s?!?？.。,，_~`-]+$/.test(n)
  if (!invalid) return n
  return username
}

/** 将后端 snake_case 用户映射为前端 User */
function mapUser(u: any): User {
  return {
    userId: u.user_id,
    username: u.username,
    email: u.email,
    nickname: normalizeNickname(u.nickname, u.username),
    status: u.status,
  }
}

export const authApi = {
  /** POST /api/v1/users/login → { access_token, refresh_token, expires_in, user } */
  login: (data: LoginRequest): Promise<LoginResponse> =>
    post<any>('/v1/users/login', data).then((res) => ({
      accessToken: res.access_token,
      refreshToken: res.refresh_token,
      expiresIn: res.expires_in,
      user: mapUser(res.user),
    })),
  /** GET /api/v1/users/me → { user_id, username, email, nickname, status } */
  me: (): Promise<User> => get<any>('/v1/users/me').then(mapUser),
}
