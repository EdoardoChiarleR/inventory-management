<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="budget-header">
          <label for="budget-slider" class="budget-label">{{ t('restocking.budget') }}</label>
          <span class="budget-value">{{ money(budget, 0) }}</span>
        </div>
        <input
          id="budget-slider"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="sliderMax"
          :step="sliderStep"
        />
        <div class="budget-scale">
          <span>{{ money(0, 0) }}</span>
          <span>{{ money(sliderMax, 0) }}</span>
        </div>
        <p class="hint">{{ t('restocking.budgetHint') }}</p>
      </div>

      <div class="summary-grid">
        <div class="summary-card">
          <div class="summary-label">{{ t('restocking.summary.spent') }}</div>
          <div class="summary-value">{{ money(totalCost) }}</div>
        </div>
        <div class="summary-card">
          <div class="summary-label">{{ t('restocking.summary.remaining') }}</div>
          <div class="summary-value">{{ money(budget - totalCost) }}</div>
        </div>
        <div class="summary-card">
          <div class="summary-label">{{ t('restocking.summary.items') }}</div>
          <div class="summary-value">{{ recommendations.length }}</div>
        </div>
        <div class="summary-card">
          <div class="summary-label">{{ t('restocking.summary.leadTime') }}</div>
          <div class="summary-value">{{ recommendations.length ? t('restocking.days', { count: leadTime }) : '-' }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommended') }} ({{ recommendations.length }})</h3>
          <button
            class="place-order"
            type="button"
            :disabled="!recommendations.length || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="message" class="notice success" role="status">
          {{ message }}
          <router-link to="/orders" class="notice-link">{{ t('restocking.viewOrders') }}</router-link>
        </div>
        <div v-if="submitError" class="notice failure" role="alert">{{ submitError }}</div>

        <div v-if="!candidates.length" class="empty">{{ t('restocking.noGrowth') }}</div>
        <div v-else-if="!recommendations.length" class="empty">{{ t('restocking.noRecommendations') }}</div>
        <div v-else class="table-container">
          <table class="restocking-table">
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th class="num">{{ t('restocking.table.currentDemand') }}</th>
                <th class="num">{{ t('restocking.table.forecastedDemand') }}</th>
                <th class="num">{{ t('restocking.table.growth') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in recommendations" :key="item.item_sku">
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ translateProductName(item.item_name) }}</td>
                <td class="num">{{ item.current_demand.toLocaleString() }}</td>
                <td class="num">{{ item.forecasted_demand.toLocaleString() }}</td>
                <td class="num growth">+{{ item.growth.toFixed(1) }}%</td>
                <td class="num">{{ item.quantity.toLocaleString() }}</td>
                <td class="num">{{ money(item.unit_cost, 2) }}</td>
                <td class="num"><strong>{{ money(item.cost, 2) }}</strong></td>
                <td class="num">{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrencyWithDecimals } from '../utils/currency'

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(0)
    const submitting = ref(false)
    const message = ref('')
    const submitError = ref('')

    // Budget amounts are kept in USD (the server's currency); money() converts for display
    const money = (amount, decimals = 2) =>
      formatCurrencyWithDecimals(amount, currentCurrency.value, decimals)

    // Only items whose demand is forecast to grow are worth restocking.
    // Quantity to order = forecast growth (forecasted minus current demand).
    // Sorted by relative growth so the fastest-growing items are funded first.
    const candidates = computed(() =>
      forecasts.value
        .filter(f => f.forecasted_demand > f.current_demand)
        .map(f => {
          const quantity = f.forecasted_demand - f.current_demand
          return {
            ...f,
            quantity,
            growth: (quantity / f.current_demand) * 100,
            cost: quantity * f.unit_cost
          }
        })
        .sort((a, b) => b.growth - a.growth)
    )

    // The slider range comes from the data: from 0 up to the cost of restocking every candidate
    const fullCost = computed(() => candidates.value.reduce((sum, c) => sum + c.cost, 0))
    const sliderStep = computed(() => (fullCost.value > 20000 ? 500 : 100))
    const sliderMax = computed(() =>
      Math.max(sliderStep.value, Math.ceil(fullCost.value / sliderStep.value) * sliderStep.value)
    )

    // Greedy fill: walk the items in priority order and take each one that still fits
    // in the remaining budget (a pricey item that does not fit must not block cheaper ones)
    const recommendations = computed(() => {
      let remaining = budget.value
      const picked = []
      for (const item of candidates.value) {
        if (item.cost <= remaining) {
          picked.push(item)
          remaining -= item.cost
        }
      }
      return picked
    })

    const totalCost = computed(() => recommendations.value.reduce((sum, r) => sum + r.cost, 0))

    // The whole order arrives when its slowest item arrives
    const leadTime = computed(() =>
      recommendations.value.reduce((max, r) => Math.max(max, r.lead_time_days), 0)
    )

    const formatDate = (dateString) => {
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      return new Date(dateString).toLocaleDateString(locale, {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    const placeOrder = async () => {
      if (!recommendations.value.length || submitting.value) return
      submitting.value = true
      message.value = ''
      submitError.value = ''
      try {
        const order = await api.createRestockingOrder({
          budget: budget.value,
          items: recommendations.value.map(r => ({ sku: r.item_sku, quantity: r.quantity }))
        })
        message.value = t('restocking.orderPlaced', {
          number: order.order_number,
          date: formatDate(order.expected_delivery)
        })
      } catch (err) {
        const detail = err.response?.data?.detail
        submitError.value = `${t('restocking.orderFailed')}: ${detail || err.message}`
      } finally {
        submitting.value = false
      }
    }

    onMounted(async () => {
      try {
        forecasts.value = await api.getDemandForecasts()
        // Start from half of the full cost, rounded to the slider step
        budget.value = Math.round(fullCost.value / 2 / sliderStep.value) * sliderStep.value
      } catch (err) {
        error.value = 'Failed to load demand forecasts: ' + err.message
      } finally {
        loading.value = false
      }
    })

    return {
      t,
      loading,
      error,
      budget,
      sliderMax,
      sliderStep,
      candidates,
      recommendations,
      totalCost,
      leadTime,
      submitting,
      message,
      submitError,
      money,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.page-header {
  margin-bottom: 1.5rem;
}

.page-header h2 {
  font-size: 1.5rem;
  color: #0f172a;
  margin: 0 0 0.25rem;
}

.page-header p {
  color: #64748b;
  margin: 0;
}

.card {
  background: white;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 1.25rem;
  margin-bottom: 1.25rem;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1rem;
}

.card-title {
  font-size: 1rem;
  color: #0f172a;
  margin: 0;
}

.budget-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 0.75rem;
}

.budget-label {
  font-size: 0.8rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #64748b;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #0f172a;
}

.budget-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #64748b;
}

.hint {
  font-size: 0.8rem;
  color: #64748b;
  margin: 0.75rem 0 0;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1rem;
  margin-bottom: 1.25rem;
}

.summary-card {
  background: white;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 1rem 1.25rem;
}

.summary-label {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #64748b;
}

.summary-value {
  font-size: 1.4rem;
  font-weight: 700;
  color: #0f172a;
  margin-top: 0.25rem;
}

.place-order {
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.55rem 1.1rem;
  font-size: 0.9rem;
  font-weight: 600;
  cursor: pointer;
}

.place-order:hover:not(:disabled) {
  background: #1e293b;
}

.place-order:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.notice {
  border-radius: 6px;
  padding: 0.75rem 1rem;
  margin-bottom: 1rem;
  font-size: 0.9rem;
}

.notice.success {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.notice.failure {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.notice-link {
  margin-left: 0.5rem;
  font-weight: 600;
  color: inherit;
}

.table-container {
  overflow-x: auto;
}

.restocking-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

.restocking-table th {
  text-align: left;
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #64748b;
  padding: 0.6rem 0.75rem;
  border-bottom: 1px solid #e2e8f0;
}

.restocking-table td {
  padding: 0.7rem 0.75rem;
  border-bottom: 1px solid #f1f5f9;
  color: #0f172a;
}

.restocking-table .num {
  text-align: right;
  white-space: nowrap;
}

.restocking-table .growth {
  color: #16a34a;
  font-weight: 600;
}

.empty,
.loading,
.error {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}

.error {
  color: #dc2626;
}

@media (max-width: 800px) {
  .summary-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
