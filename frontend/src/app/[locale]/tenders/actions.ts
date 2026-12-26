"use server";

import { revalidatePath } from "next/cache";

export async function revalidateTendersWorkspace(locale = "en") {
  revalidatePath(`/${locale}/tenders`, "layout");
}
