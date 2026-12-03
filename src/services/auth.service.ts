import { createSupabaseAdminClient, createSupabaseServerClient } from "@/lib/supabase/server";

export interface ServerAuthContext {
  profileId: string;
  email: string;
  isStaff: boolean;
  isSuperAdmin: boolean;
  permissions: Set<string>;
  businessId?: string;
  businessStatus?: string;
}

export async function requireServerAuth(): Promise<ServerAuthContext> {
  const supabase = createSupabaseServerClient();
  const { data: userData, error } = await supabase.auth.getUser();
  if (error || !userData.user) {
    throw new Error("UNAUTHORIZED");
  }

  const adminDb = createSupabaseAdminClient();
  const { data: profile, error: profErr } = await adminDb
    .from("profiles")
    .select("id, email, is_staff, is_active, role_id, roles(code, is_super_admin)")
    .eq("auth_user_id", userData.user.id)
    .single();

  if (profErr || !profile || !profile.is_active) {
    throw new Error("UNAUTHORIZED");
  }

  const perms = new Set<string>();
  const roleObj = Array.isArray(profile.roles) ? profile.roles[0] : profile.roles;
  const isSuper = Boolean(roleObj?.is_super_admin);

  if (profile.is_staff && !isSuper) {
    const { data: rolePerms } = await adminDb
      .from("role_permissions")
      .select("permissions(code)")
      .eq("role_id", profile.role_id);
    for (const row of rolePerms || []) {
      const p = Array.isArray(row.permissions) ? row.permissions[0] : row.permissions;
      if (p?.code) perms.add(p.code);
    }
  }

  let businessId: string | undefined;
  let businessStatus: string | undefined;
  if (!profile.is_staff) {
    const { data: biz } = await adminDb
      .from("businesses")
      .select("id, status")
      .eq("owner_profile_id", profile.id)
      .single();
    businessId = biz?.id;
    businessStatus = biz?.status;
  }

  return {
    profileId: profile.id,
    email: profile.email,
    isStaff: profile.is_staff,
    isSuperAdmin: isSuper,
    permissions: perms,
    businessId,
    businessStatus,
  };
}

export function assertPermission(ctx: ServerAuthContext, permission: string): void {
  if (!ctx.isStaff) throw new Error("FORBIDDEN");
  if (!ctx.isSuperAdmin && !ctx.permissions.has(permission)) {
    throw new Error(`FORBIDDEN:${permission}`);
  }
}
