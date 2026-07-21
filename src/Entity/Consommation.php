<?php

namespace App\Entity;

use App\Repository\ConsommationRepository;
use Doctrine\ORM\Mapping as ORM;

#[ORM\Entity(repositoryClass: ConsommationRepository::class)]
class Consommation
{
    #[ORM\Id]
    #[ORM\GeneratedValue]
    #[ORM\Column]
    private ?int $id = null;

    #[ORM\Column(length: 20)]
    private ?string $mois = null;

    #[ORM\Column]
    private ?int $dataMo = null;

    #[ORM\Column]
    private ?int $minutesAppel = null;

    #[ORM\Column]
    private ?int $smsCount = null;

    #[ORM\Column]
    private ?float $montantFacture = null;

    #[ORM\Column]
    private ?bool $facturePayee = null;

    #[ORM\ManyToOne(inversedBy: 'consommations')]
    #[ORM\JoinColumn(nullable: false)]
    private ?Client $client = null;

    public function getId(): ?int
    {
        return $this->id;
    }

    public function getMois(): ?string
    {
        return $this->mois;
    }

    public function setMois(string $mois): static
    {
        $this->mois = $mois;

        return $this;
    }

    public function getDataMo(): ?int
    {
        return $this->dataMo;
    }

    public function setDataMo(int $dataMo): static
    {
        $this->dataMo = $dataMo;

        return $this;
    }

    public function getMinutesAppel(): ?int
    {
        return $this->minutesAppel;
    }

    public function setMinutesAppel(int $minutesAppel): static
    {
        $this->minutesAppel = $minutesAppel;

        return $this;
    }

    public function getSmsCount(): ?int
    {
        return $this->smsCount;
    }

    public function setSmsCount(int $smsCount): static
    {
        $this->smsCount = $smsCount;

        return $this;
    }

    public function getMontantFacture(): ?float
    {
        return $this->montantFacture;
    }

    public function setMontantFacture(float $montantFacture): static
    {
        $this->montantFacture = $montantFacture;

        return $this;
    }

    public function isFacturePayee(): ?bool
    {
        return $this->facturePayee;
    }

    public function setFacturePayee(bool $facturePayee): static
    {
        $this->facturePayee = $facturePayee;

        return $this;
    }

    public function getClient(): ?Client
    {
        return $this->client;
    }

    public function setClient(?Client $client): static
    {
        $this->client = $client;

        return $this;
    }
}
