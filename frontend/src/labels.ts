import type { Priority, TicketFields, TicketStatus } from './api'

const PRIORITIES: Record<Priority, string> = {
  low: 'Baja',
  medium: 'Media',
  high: 'Alta',
  urgent: 'Urgente',
}

const STATUSES: Record<TicketStatus, string> = {
  open: 'Abierto',
  in_progress: 'En curso',
  closed: 'Cerrado',
}

export const FIELDS: [keyof TicketFields, string][] = [
  ['title', 'Título'],
  ['priority', 'Prioridad'],
  ['status', 'Estado'],
  ['incident_id', 'Incidente'],
  ['description', 'Descripción'],
]

export function formatField(field: keyof TicketFields, value: string | number | null): string {
  if (value === null) return 'Ninguno'
  if (field === 'priority') return PRIORITIES[value as Priority] ?? value
  if (field === 'status') return STATUSES[value as TicketStatus] ?? value
  return field === 'incident_id' ? `#${value}` : String(value)
}

export const AGENTS: Record<string, string> = {
  orchestrator: 'Decidiendo el siguiente paso',
  incidents_agent: 'Consultando incidentes',
  docs_agent: 'Buscando en la documentación',
  tickets_agent: 'Consultando tickets',
  draft_ticket: 'Redactando el ticket',
  draft_update: 'Preparando los cambios',
  apply_proposal: 'Guardando el ticket',
  responder: 'Escribiendo la respuesta',
}
