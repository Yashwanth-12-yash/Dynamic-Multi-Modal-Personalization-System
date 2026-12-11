import { useEffect, useState } from "react";
import { Edit3, Eye, Plus, Search, Trash2, UserPlus, Users, X } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { customersApi, extractApiError } from "../services/api";
import type { Customer, CustomerCreatePayload } from "../types/api";

const EMPTY_FORM: CustomerCreatePayload = {
  customer_id: "",
  display_name: "",
  age_group: "25-34",
  interests: [],
  preferred_categories: [],
  budget_preference: "mid-range",
  preferred_channel: "email",
  behavior_notes: "",
  browsing_history: [],
  purchase_history: [],
  engagement_score: 0.75,
};

export function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [budgetFilter, setBudgetFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<Customer | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<CustomerCreatePayload>(EMPTY_FORM);
  const [interestsText, setInterestsText] = useState("");
  const [categoriesText, setCategoriesText] = useState("");
  const [browsingText, setBrowsingText] = useState("");
  const [purchasesText, setPurchasesText] = useState("");
  const [saving, setSaving] = useState(false);

  const loadCustomers = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await customersApi.list({
        search: search || undefined,
        budget: budgetFilter || undefined,
        page_size: 50,
      });
      setCustomers(res.items);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCustomers();
  }, [budgetFilter]);

  const openCreateModal = () => {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setInterestsText("technology, wireless audio");
    setCategoriesText("Wireless Headphones");
    setBrowsingText("studio headphones, smart speakers");
    setPurchasesText("USB-C DAC Adapter");
    setModalOpen(true);
  };

  const openEditModal = (c: Customer) => {
    setEditingId(c.customer_id);
    setForm({
      customer_id: c.customer_id,
      display_name: c.display_name,
      age_group: c.age_group,
      interests: c.interests,
      preferred_categories: c.preferred_categories,
      budget_preference: c.budget_preference,
      preferred_channel: c.preferred_channel,
      behavior_notes: c.behavior_notes || "",
      browsing_history: c.browsing_history,
      purchase_history: c.purchase_history,
      engagement_score: c.engagement_score,
    });
    setInterestsText(c.interests.join(", "));
    setCategoriesText(c.preferred_categories.join(", "));
    setBrowsingText(c.browsing_history.join(", "));
    setPurchasesText(c.purchase_history.map((p) => p.product || "").filter(Boolean).join(", "));
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    const splitCsv = (val: string) =>
      val
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean);

    const payload: CustomerCreatePayload = {
      ...form,
      customer_id: form.customer_id?.trim() || undefined,
      interests: splitCsv(interestsText),
      preferred_categories: splitCsv(categoriesText),
      browsing_history: splitCsv(browsingText),
      purchase_history: splitCsv(purchasesText).map((product) => ({
        product,
        price_tier: form.budget_preference,
      })),
    };

    try {
      if (editingId) {
        const updated = await customersApi.update(editingId, payload);
        if (selected?.customer_id === editingId) setSelected(updated);
      } else {
        await customersApi.create(payload);
      }
      setModalOpen(false);
      await loadCustomers();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (customerId: string) => {
    try {
      await customersApi.remove(customerId);
      if (selected?.customer_id === customerId) setSelected(null);
      await loadCustomers();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Customer Profiles</h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage customer segments, budget preferences, browsing signals, and purchase history.
          </p>
        </div>
        <button type="button" onClick={openCreateModal} className="btn-primary">
          <Plus className="h-4 w-4" />
          New Customer Profile
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="glass-card flex flex-wrap items-center gap-3 p-4">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
          <input
            className="input-dark pl-10"
            placeholder="Search by customer ID, display name, or channel..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadCustomers()}
          />
        </div>
        <select
          className="input-dark w-auto min-w-[160px]"
          value={budgetFilter}
          onChange={(e) => setBudgetFilter(e.target.value)}
        >
          <option value="">All Budgets</option>
          <option value="affordable">Affordable</option>
          <option value="mid-range">Mid-Range</option>
          <option value="premium">Premium</option>
          <option value="luxury">Luxury</option>
        </select>
        <button type="button" onClick={loadCustomers} className="btn-secondary">
          Search
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {loading ? (
            <div className="space-y-3">
              {[...Array(4)].map((_, idx) => (
                <div key={idx} className="h-24 animate-pulse rounded-2xl bg-navy-900 border border-slate-800" />
              ))}
            </div>
          ) : customers.length === 0 ? (
            <EmptyState
              icon={Users}
              title="No matching customer profiles"
              description="Create a customer profile to feed behavioral context into the personalization engine."
              actionLabel="Add Customer"
              onAction={openCreateModal}
            />
          ) : (
            <div className="space-y-3">
              {customers.map((c) => (
                <div
                  key={c.customer_id}
                  onClick={() => setSelected(c)}
                  className={`glass-card cursor-pointer p-4 transition hover:border-electric-500/40 ${
                    selected?.customer_id === c.customer_id ? "border-electric-500/60 bg-navy-850/90" : ""
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <span className="rounded-lg bg-electric-500/15 px-2 py-0.5 text-xs font-semibold text-electric-400">
                          {c.customer_id}
                        </span>
                        <h3 className="text-base font-semibold text-white">{c.display_name}</h3>
                        <span className="rounded-full border border-violetaccent-500/30 bg-violetaccent-500/10 px-2.5 py-0.5 text-xs capitalize text-violetaccent-400">
                          {c.budget_preference}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-slate-400">
                        Age {c.age_group} · Channel: <span className="text-slate-200">{c.preferred_channel}</span> ·
                        Engagement: <span className="text-emerald-400">{(c.engagement_score * 100).toFixed(0)}%</span>
                      </p>
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {c.interests.map((interest) => (
                          <span
                            key={interest}
                            className="rounded-md bg-slate-800/90 px-2 py-0.5 text-[11px] text-slate-300"
                          >
                            {interest}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setSelected(c)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
                        title="View details"
                      >
                        <Eye className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => openEditModal(c)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-electric-400"
                        title="Edit customer"
                      >
                        <Edit3 className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(c.customer_id)}
                        className="rounded-lg p-2 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400"
                        title="Delete customer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="glass-card p-5 h-fit">
          {selected ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div>
                  <p className="text-xs font-semibold text-electric-400">{selected.customer_id}</p>
                  <h3 className="text-lg font-bold text-white">{selected.display_name}</h3>
                </div>
                <span className="rounded-full bg-violetaccent-500/15 px-3 py-1 text-xs font-medium capitalize text-violetaccent-400">
                  {selected.budget_preference}
                </span>
              </div>
              <div className="space-y-3 text-xs">
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">Preferred Categories</p>
                  <p className="mt-1 text-slate-200">{selected.preferred_categories.join(", ") || "None"}</p>
                </div>
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">Browsing History</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                    {selected.browsing_history.length ? (
                      selected.browsing_history.map((b, i) => <li key={i}>{b}</li>)
                    ) : (
                      <li>No browsing signals</li>
                    )}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">Purchase History</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                    {selected.purchase_history.length ? (
                      selected.purchase_history.map((p, i) => (
                        <li key={i}>
                          {p.product} {p.price_tier ? `(${p.price_tier})` : ""}
                        </li>
                      ))
                    ) : (
                      <li>No purchases recorded</li>
                    )}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold uppercase tracking-wider text-slate-500">Behavior Notes</p>
                  <p className="mt-1 text-slate-300">{selected.behavior_notes || "None"}</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="py-10 text-center text-sm text-slate-400">
              <UserPlus className="mx-auto mb-2 h-8 w-8 text-slate-600" />
              Select a customer card to inspect browsing history, purchases, and behavior signals.
            </div>
          )}
        </div>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="glass-card max-h-[90vh] w-full max-w-2xl overflow-y-auto p-6">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2 className="text-lg font-semibold text-white">
                {editingId ? `Edit Customer (${editingId})` : "Create Customer Profile"}
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSave} className="mt-4 grid gap-4 sm:grid-cols-2">
              {!editingId && (
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Customer ID (optional)
                  </label>
                  <input
                    className="input-dark"
                    placeholder="e.g. CUST006"
                    value={form.customer_id || ""}
                    onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
                  />
                </div>
              )}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Display Name *</label>
                <input
                  className="input-dark"
                  required
                  value={form.display_name}
                  onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Age Group</label>
                <select
                  className="input-dark"
                  value={form.age_group}
                  onChange={(e) => setForm({ ...form, age_group: e.target.value })}
                >
                  <option value="18-24">18-24</option>
                  <option value="25-34">25-34</option>
                  <option value="35-44">35-44</option>
                  <option value="45-54">45-54</option>
                  <option value="55+">55+</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Budget Preference</label>
                <select
                  className="input-dark"
                  value={form.budget_preference}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      budget_preference: e.target.value as CustomerCreatePayload["budget_preference"],
                    })
                  }
                >
                  <option value="affordable">Affordable</option>
                  <option value="mid-range">Mid-Range</option>
                  <option value="premium">Premium</option>
                  <option value="luxury">Luxury</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Preferred Channel</label>
                <select
                  className="input-dark"
                  value={form.preferred_channel}
                  onChange={(e) => setForm({ ...form, preferred_channel: e.target.value })}
                >
                  <option value="email">Email</option>
                  <option value="social_media">Social Media</option>
                  <option value="push">Mobile Push</option>
                  <option value="web">Web Banner</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Engagement Score ({form.engagement_score.toFixed(2)})
                </label>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  className="w-full accent-electric-500"
                  value={form.engagement_score}
                  onChange={(e) => setForm({ ...form, engagement_score: Number(e.target.value) })}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Interests (comma-separated)
                </label>
                <input
                  className="input-dark"
                  value={interestsText}
                  onChange={(e) => setInterestsText(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Preferred Product Categories (comma-separated)
                </label>
                <input
                  className="input-dark"
                  value={categoriesText}
                  onChange={(e) => setCategoriesText(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Browsing History (comma-separated)
                </label>
                <input
                  className="input-dark"
                  value={browsingText}
                  onChange={(e) => setBrowsingText(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Previous Purchases (comma-separated product names)
                </label>
                <input
                  className="input-dark"
                  value={purchasesText}
                  onChange={(e) => setPurchasesText(e.target.value)}
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">Behavior Notes</label>
                <textarea
                  rows={2}
                  className="input-dark"
                  value={form.behavior_notes || ""}
                  onChange={(e) => setForm({ ...form, behavior_notes: e.target.value })}
                />
              </div>
              <div className="flex justify-end gap-2 pt-2 sm:col-span-2">
                <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">
                  Cancel
                </button>
                <button type="submit" disabled={saving} className="btn-primary">
                  {saving ? "Saving..." : editingId ? "Update Customer" : "Create Customer"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
