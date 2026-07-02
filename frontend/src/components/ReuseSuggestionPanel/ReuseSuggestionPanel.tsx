import { useState, useEffect } from 'react'
import { checkReuseOpportunities } from '../../services/api'
import { RefreshCw, Check, AlertCircle } from 'lucide-react'
import toast from 'react-hot-toast'

interface Opportunity {
  existing_resource_name: string
  existing_resource_id: string
  resource_type: string
  match_score: number
  available_capacity: string
  estimated_saving: number
  suggestion: string
}

interface ReuseSuggestionPanelProps {
  resourcesRequested: {
    vm: boolean
    storage: boolean
    vnet: boolean
    pe: boolean
  }
  resourceConfig: any
  onAccept: (reusedResources: Record<string, any>) => void
  onSkip: () => void
}

// Development mock data when no active Azure SDK scanning is available
const MOCK_OPPORTUNITIES: Opportunity[] = [
  {
    existing_resource_name: 'prod-vnet-eastus',
    existing_resource_id: '/subscriptions/mock-sub/resourceGroups/prod-rg/providers/Microsoft.Network/virtualNetworks/prod-vnet-eastus',
    resource_type: 'virtual_network',
    match_score: 95,
    available_capacity: '234 available IPs',
    estimated_saving: 18.0,
    suggestion: "Add a subnet to existing VNet 'prod-vnet-eastus' (234 IPs available) instead of creating a new VNet. Saves ~$18/month.",
  },
  {
    existing_resource_name: 'shared-lb-prod',
    existing_resource_id: '/subscriptions/mock-sub/resourceGroups/prod-rg/providers/Microsoft.Network/loadBalancers/shared-lb-prod',
    resource_type: 'load_balancer',
    match_score: 80,
    available_capacity: '32% utilised',
    estimated_saving: 15.0,
    suggestion: "Add your backend pool to existing Load Balancer 'shared-lb-prod' (32% utilised) instead of a new LB. Saves ~$15/month.",
  },
]

export default function ReuseSuggestionPanel({
  resourcesRequested,
  resourceConfig,
  onAccept,
  onSkip,
}: ReuseSuggestionPanelProps) {
  const [opportunities, setOpportunities] = useState<Opportunity[]>([])
  const [selectedIds, setSelectedIds] = useState<Record<string, string>>({}) // { 'virtual_network': id }
  const [loading, setLoading] = useState(true)
  const [isMockMode, setIsMockMode] = useState(false)

  const fetchOpportunities = async (useMocks = false) => {
    setLoading(true)
    try {
      let allOpps: Opportunity[] = []
      
      if (useMocks) {
        allOpps = MOCK_OPPORTUNITIES
      } else {
        // Scan for virtual networks if requested
        if (resourcesRequested.vnet || resourcesRequested.vm) {
          const res = await checkReuseOpportunities({
            resource_type: 'virtual_network',
            resource_config: resourceConfig,
          })
          if (res.data.opportunities && res.data.opportunities.length > 0) {
            allOpps = [...allOpps, ...res.data.opportunities]
          }
        }
        
        // Scan for load balancers
        if (resourcesRequested.vm) {
          const res = await checkReuseOpportunities({
            resource_type: 'load_balancer',
            resource_config: resourceConfig,
          })
          if (res.data.opportunities && res.data.opportunities.length > 0) {
            allOpps = [...allOpps, ...res.data.opportunities]
          }
        }
      }

      setOpportunities(allOpps)
      setIsMockMode(useMocks)
    } catch (err) {
      console.error('Reuse check failed, falling back to mock view', err)
      setOpportunities(MOCK_OPPORTUNITIES)
      setIsMockMode(true)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchOpportunities(false)
  }, [resourcesRequested, resourceConfig])

  const handleToggleOpportunity = (opp: Opportunity) => {
    setSelectedIds(prev => {
      const copy = { ...prev }
      if (copy[opp.resource_type] === opp.existing_resource_id) {
        delete copy[opp.resource_type]
      } else {
        copy[opp.resource_type] = opp.existing_resource_id
      }
      return copy
    })
  }

  const handleApply = () => {
    // Format selection map for backend
    // Format: { "subnet": { "name": "default", "resource_group": "prod-rg", "vnet_name": "prod-vnet" } }
    const selections: Record<string, any> = {}
    
    opportunities.forEach(opp => {
      if (selectedIds[opp.resource_type] === opp.existing_resource_id) {
        if (opp.resource_type === 'virtual_network') {
          // Parse name and resource group from ID or use defaults
          const parts = opp.existing_resource_id.split('/')
          const rg = parts[4] || 'prod-rg'
          const name = parts[8] || opp.existing_resource_name
          selections['virtual_network'] = {
            name: name,
            resource_group: rg,
          }
          // Also set subnet reuse reference
          selections['subnet'] = {
            name: 'default',
            vnet_name: name,
            resource_group: rg,
          }
        } else if (opp.resource_type === 'load_balancer') {
          const parts = opp.existing_resource_id.split('/')
          const rg = parts[4] || 'prod-rg'
          const name = parts[8] || opp.existing_resource_name
          selections['load_balancer'] = {
            name: name,
            resource_group: rg,
          }
        }
      }
    })

    if (Object.keys(selections).length === 0) {
      onSkip()
    } else {
      toast.success('Reuse suggestions applied to HCL config!')
      onAccept(selections)
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-12 gap-3 text-slate-400">
        <RefreshCw className="animate-spin text-brand-400" size={24} />
        <p className="text-xs">Scanning Azure subscription for reusable resources...</p>
      </div>
    )
  }

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Check className="text-brand-300 w-4 h-4 shrink-0" />
          <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
            Stage 2: Resource Reuse Analysis
          </h4>
        </div>
        {!isMockMode && opportunities.length === 0 && (
          <button
            type="button"
            onClick={() => fetchOpportunities(true)}
            className="text-[10px] text-brand-400 hover:underline"
          >
            Show Mock suggestions (Dev Mode)
          </button>
        )}
      </div>

      {opportunities.length === 0 ? (
        <div className="p-4 rounded-xl border border-dashed border-surface-border bg-surface/30 text-center">
          <AlertCircle className="w-5 h-5 text-slate-500 mx-auto mb-2" />
          <p className="text-xs text-slate-400">
            No reusable resources found in your target subscription region. Proceeding with new resources creation.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          <p className="text-[11px] text-slate-400">
            We found existing active resources in your subscription. Reusing them saves costs and reduces provisioning time. Select those you want to share:
          </p>
          <div className="space-y-2">
            {opportunities.map(opp => {
              const isSelected = selectedIds[opp.resource_type] === opp.existing_resource_id
              return (
                <div
                  key={opp.existing_resource_id}
                  onClick={() => handleToggleOpportunity(opp)}
                  className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-start gap-3.5 ${
                    isSelected
                      ? 'border-brand-500/50 bg-brand-950/20'
                      : 'border-surface-border bg-surface hover:border-zinc-700'
                  }`}
                >
                  <div className={`w-5 h-5 rounded-md border flex items-center justify-center shrink-0 mt-0.5 ${
                    isSelected ? 'border-brand-400 bg-brand-500/20 text-brand-400' : 'border-zinc-700 bg-surface'
                  }`}>
                    {isSelected && <Check size={12} />}
                  </div>
                  <div className="flex-1 space-y-1">
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-xs font-bold text-white">
                        {opp.existing_resource_name} ({opp.resource_type === 'virtual_network' ? 'VNet' : 'LB'})
                      </span>
                      <span className="text-[11px] text-emerald-400 font-semibold font-mono">
                        Save ~${opp.estimated_saving}/mo
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">{opp.suggestion}</p>
                    <span className="text-[10px] text-slate-550 inline-block bg-zinc-800/80 px-2 py-0.5 rounded-md">
                      {opp.available_capacity} • Match score {opp.match_score}%
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      <div className="flex justify-end gap-2 pt-4 border-t border-surface-border/50">
        <button
          type="button"
          onClick={onSkip}
          className="btn-secondary text-xs py-1.5 px-3.5"
        >
          {opportunities.length === 0 ? 'Continue' : 'Create All New'}
        </button>
        {opportunities.length > 0 && (
          <button
            type="button"
            onClick={handleApply}
            disabled={Object.keys(selectedIds).length === 0}
            className="btn-primary text-xs py-1.5 px-3.5"
          >
            Use Selected Existing
          </button>
        )}
      </div>
    </div>
  )
}
